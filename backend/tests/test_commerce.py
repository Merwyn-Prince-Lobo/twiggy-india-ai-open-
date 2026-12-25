from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.database import get_session, init_db
from app.db.models import (
    CartItem,
    Diet,
    Dish,
    OrderConfirmation,
    Restaurant,
    User,
    VegType,
)
from app.main import create_app
from app.db.seed import seed_database
from app.services.commerce import (
    add_to_cart,
    advance_order_status,
    cancel_order,
    place_order,
    preview_order,
    remove_from_cart,
    search_restaurants,
    track_order,
)
from app.services.errors import ConflictError, NotFoundError, ServiceError
from app.services.auth import issue_access_token


@pytest.fixture
def session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    init_db(engine)
    with Session(engine) as test_session:
        seed_database(test_session)
        test_session.flush()
        yield test_session
    engine.dispose()


def _new_user(session: Session, **values: object) -> User:
    user = User(**values)
    session.add(user)
    session.flush()
    return user


def test_add_cart_checks_allergens_and_diet(session: Session) -> None:
    user = _new_user(session, diet=Diet.veg, allergens=["PEANUT"])
    peanut_dish = next(
        (
            dish
            for dish in session.scalars(
                select(Dish).where(Dish.veg_type == VegType.veg)
            )
            if "peanut" in dish.allergens
        ),
        None,
    )
    assert peanut_dish is not None
    assert peanut_dish.restaurant.is_open
    with pytest.raises(ServiceError, match="allergen"):
        add_to_cart(session, user.id, peanut_dish.id)

    nonveg_user = _new_user(session, diet=Diet.veg)
    with pytest.raises(ServiceError, match="vegetarian diet"):
        add_to_cart(session, nonveg_user.id, "D0002")


def test_jain_and_eggetarian_diet_constraints(session: Session) -> None:
    jain_user = _new_user(session, diet=Diet.jain)
    non_jain_dish = session.scalar(
        select(Dish)
        .join(Restaurant)
        .where(
            Restaurant.is_open.is_(True),
            Dish.veg_type == VegType.veg,
            Dish.jain_friendly.is_(False),
        )
    )
    jain_dish = session.scalar(
        select(Dish)
        .join(Restaurant)
        .where(
            Restaurant.is_open.is_(True),
            Dish.veg_type == VegType.veg,
            Dish.jain_friendly.is_(True),
        )
    )
    assert non_jain_dish is not None
    assert jain_dish is not None
    with pytest.raises(ServiceError, match="Jain-friendly"):
        add_to_cart(session, jain_user.id, non_jain_dish.id)
    add_to_cart(session, jain_user.id, jain_dish.id)

    egg_user = _new_user(session, diet=Diet.eggetarian)
    egg_dish = session.scalar(
        select(Dish)
        .join(Restaurant)
        .where(
            Restaurant.is_open.is_(True),
            Dish.veg_type == VegType.egg,
        )
    )
    assert egg_dish is not None
    add_to_cart(session, egg_user.id, egg_dish.id)
    with pytest.raises(ServiceError, match="eggetarian diet"):
        add_to_cart(session, egg_user.id, "D0002")


def test_requested_budget_is_enforced_by_cart_and_preview_services(
    session: Session,
) -> None:
    user = _new_user(session, diet=Diet.veg)
    with pytest.raises(ConflictError, match="maximum total"):
        add_to_cart(session, user.id, "D0001", max_total=300)
    assert session.scalar(select(CartItem)) is None

    add_to_cart(session, user.id, "D0001")
    with pytest.raises(ConflictError, match="maximum total"):
        preview_order(session, user.id, max_total=300)
    assert session.scalar(select(OrderConfirmation)) is None


def test_confirmation_is_voided_after_cart_changes(session: Session) -> None:
    user = _new_user(session, diet=Diet.veg)
    add_to_cart(session, user.id, "D0001")
    preview = preview_order(session, user.id)
    add_to_cart(session, user.id, "D0005")

    confirmation = session.get(OrderConfirmation, preview["confirmation_id"])
    assert confirmation is not None
    assert confirmation.used_at is not None
    with pytest.raises(ConflictError, match="already been used"):
        place_order(
            session,
            user.id,
            preview["confirmation_id"],
            user_confirmed=True,
        )


def test_removing_cart_item_voids_preview(session: Session) -> None:
    user = _new_user(session, diet=Diet.veg)
    add_to_cart(session, user.id, "D0001")
    preview = preview_order(session, user.id)

    cart = remove_from_cart(session, user.id, "D0001")
    assert cart["items"] == []
    confirmation = session.get(OrderConfirmation, preview["confirmation_id"])
    assert confirmation is not None
    assert confirmation.used_at is not None


def test_preview_and_place_recheck_user_diet_and_confirmation_is_single_use(
    session: Session,
) -> None:
    user = _new_user(session, diet=Diet.nonveg)
    add_to_cart(session, user.id, "D0002")

    user.diet = Diet.veg
    with pytest.raises(ServiceError, match="vegetarian diet"):
        preview_order(session, user.id)

    user.diet = Diet.nonveg
    preview = preview_order(session, user.id)
    user.diet = Diet.veg
    with pytest.raises(ServiceError, match="vegetarian diet"):
        place_order(
            session,
            user.id,
            preview["confirmation_id"],
            user_confirmed=True,
        )

    user.diet = Diet.nonveg
    order = place_order(
        session, user.id, preview["confirmation_id"], user_confirmed=True
    )
    assert order["status"] == "PLACED"
    with pytest.raises(ConflictError, match="invalid for this user or cart"):
        place_order(
            session,
            user.id,
            preview["confirmation_id"],
            user_confirmed=True,
        )


def test_expired_confirmation_cannot_place_order(session: Session) -> None:
    user = _new_user(session, diet=Diet.veg)
    add_to_cart(session, user.id, "D0001")
    preview = preview_order(session, user.id, confirmation_ttl_seconds=-1)

    with pytest.raises(ConflictError, match="expired"):
        place_order(
            session,
            user.id,
            preview["confirmation_id"],
            user_confirmed=True,
        )


def test_place_rechecks_restaurant_open_status(session: Session) -> None:
    user = _new_user(session, diet=Diet.veg)
    add_to_cart(session, user.id, "D0001")
    preview = preview_order(session, user.id)
    restaurant = session.get(Restaurant, "R001")
    assert restaurant is not None
    restaurant.is_open = False

    with pytest.raises(ConflictError, match="closed"):
        place_order(
            session,
            user.id,
            preview["confirmation_id"],
            user_confirmed=True,
        )


def test_closed_restaurants_cannot_add_to_cart(session: Session) -> None:
    closed_dish = session.scalar(
        select(Dish)
        .join(Restaurant)
        .where(Restaurant.is_open.is_(False))
        .limit(1)
    )
    assert closed_dish is not None
    user = _new_user(session, diet=Diet.nonveg)

    with pytest.raises(ConflictError, match="closed"):
        add_to_cart(session, user.id, closed_dish.id)


def test_order_operations_are_scoped_to_the_owner(session: Session) -> None:
    owner = _new_user(session, diet=Diet.veg)
    other_user = _new_user(session, diet=Diet.veg)
    add_to_cart(session, owner.id, "D0001")
    preview = preview_order(session, owner.id)
    order = place_order(
        session, owner.id, preview["confirmation_id"], user_confirmed=True
    )

    with pytest.raises(NotFoundError):
        track_order(session, other_user.id, order["id"])
    assert track_order(session, owner.id, order["id"])["status"] == "PLACED"
    assert (
        advance_order_status(session, owner.id, order["id"])["status"] == "ACCEPTED"
    )
    assert cancel_order(session, owner.id, order["id"])["status"] == "CANCELLED"


def test_restaurant_search_uses_dish_and_distance_filters(session: Session) -> None:
    restaurant = session.get(Restaurant, "R001")
    assert restaurant is not None
    results = search_restaurants(
        session,
        city="bengaluru",
        veg_type=VegType.veg,
        max_price=400,
        latitude=12.9716,
        longitude=77.5946,
    )

    selected = next(result for result in results if result["id"] == "R001")
    assert selected["delivery_eta_minutes"] is not None
    assert selected["delivery_eta_minutes"] >= 10
    with pytest.raises(ServiceError, match="coordinates"):
        search_restaurants(session, max_delivery_eta=30)


def test_rest_api_exposes_catalog_and_maps_service_errors(session: Session) -> None:
    app = create_app()

    def override_session() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_session] = override_session
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.get("/api/restaurants", params={"city": "Bengaluru"})
        assert response.status_code == 200
        assert response.json()[0]["id"] == "R001"

        user = _new_user(session, diet=Diet.veg)
        headers = {"Authorization": f"Bearer {issue_access_token(user.id)}"}
        add_response = client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": "D0001", "quantity": 2},
        )
        assert add_response.status_code == 200
        assert add_response.json()["subtotal"] == 686

        preview_response = client.post("/api/cart/preview", headers=headers)
        assert preview_response.status_code == 200
        confirmation_id = preview_response.json()["confirmation_id"]

        order_response = client.post(
            "/api/orders",
            headers=headers,
            json={
                "confirmation_id": confirmation_id,
                "user_confirmed": True,
            },
        )
        assert order_response.status_code == 200
        order_id = order_response.json()["id"]
        assert order_response.json()["status"] == "PLACED"

        advance_response = client.post(
            f"/api/orders/{order_id}/simulate-next", headers=headers
        )
        assert advance_response.status_code == 200
        assert advance_response.json()["status"] == "ACCEPTED"

        missing_user = client.get(
            "/api/cart", headers={"Authorization": "Bearer invalid"}
        )
        assert missing_user.status_code == 401
        assert missing_user.json() == {"detail": "Invalid or expired bearer token"}
    app.dependency_overrides.clear()


def test_order_requires_preview_confirmation_and_second_high_value_confirmation(
    session: Session,
) -> None:
    user = _new_user(session, diet=Diet.veg)
    add_to_cart(session, user.id, "D0001", quantity=6)
    preview = preview_order(session, user.id)
    confirmation_id = preview["confirmation_id"]

    with pytest.raises(ConflictError, match="Explicit user confirmation"):
        place_order(session, user.id, confirmation_id, user_confirmed=False)
    with pytest.raises(ConflictError, match="second confirmation"):
        place_order(
            session,
            user.id,
            confirmation_id,
            user_confirmed=True,
            high_value_confirmed=True,
        )

    first_confirmation = place_order(
        session, user.id, confirmation_id, user_confirmed=True
    )
    assert first_confirmation["status"] == "AWAITING_HIGH_VALUE_CONFIRMATION"
    assert first_confirmation["subtotal"] == 2058

    assert (
        place_order(session, user.id, confirmation_id, user_confirmed=True)["status"]
        == "AWAITING_HIGH_VALUE_CONFIRMATION"
    )

    order = place_order(
        session,
        user.id,
        confirmation_id,
        user_confirmed=True,
        high_value_confirmed=True,
    )
    assert order["status"] == "PLACED"


def test_orders_at_or_below_2000_need_only_one_confirmation(
    session: Session,
) -> None:
    user = _new_user(session, diet=Diet.veg)
    add_to_cart(session, user.id, "D0001")
    preview = preview_order(session, user.id)
    assert (
        place_order(
            session,
            user.id,
            preview["confirmation_id"],
            user_confirmed=True,
        )["status"]
        == "PLACED"
    )
