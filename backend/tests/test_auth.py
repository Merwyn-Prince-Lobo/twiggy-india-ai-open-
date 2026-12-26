from collections.abc import Iterator
import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.database import get_session, init_db
from app.db.models import Diet, Restaurant, User
from app.db.seed import seed_database
from app.main import create_app
import app.mcp_server.server as mcp_server_module
from app.mcp_server.server import JwtTokenVerifier, create_mcp_server
from app.services.auth import (
    PASSWORD_HASHER,
    decode_access_token,
    issue_access_token,
)
from app.services.commerce import (
    add_to_cart,
    place_order,
    preview_order,
    track_order,
    view_cart,
)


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


def _new_user(session: Session, email: str) -> User:
    user = User(email=email, diet=Diet.veg)
    session.add(user)
    session.flush()
    return user


def _client(session: Session) -> TestClient:
    app = create_app()

    def override_session() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_session] = override_session
    return TestClient(app, base_url="http://127.0.0.1")


def _user_id_from_token(token: str) -> str:
    payload = decode_access_token(token)
    assert payload is not None
    return str(payload["sub"])


def test_x_user_id_alone_is_rejected(session: Session) -> None:
    user = _new_user(session, "alice@example.test")

    with _client(session) as client:
        response = client.get("/api/cart", headers={"X-User-ID": user.id})

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_mcp_endpoint_rejects_requests_without_bearer_auth(
    session: Session,
) -> None:
    with _client(session) as client:
        response = client.get("/mcp")

    assert response.status_code == 401
    assert "bearer" in response.headers.get("www-authenticate", "").casefold()


def test_web_cors_uses_configured_origin(
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WEB_ORIGINS", "https://ui.example.test")

    with _client(session) as client:
        allowed = client.options(
            "/api/cities",
            headers={
                "Origin": "https://ui.example.test",
                "Access-Control-Request-Method": "GET",
            },
        )
        blocked = client.options(
            "/api/cities",
            headers={
                "Origin": "https://blocked.example.test",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "https://ui.example.test"
    assert "access-control-allow-origin" not in blocked.headers


def test_mcp_transport_security_uses_configured_hosts_and_origins(
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MCP_ALLOWED_HOSTS", "allowed.example.test")
    monkeypatch.setenv("MCP_ALLOWED_ORIGINS", "https://ui.example.test")
    user = _new_user(session, "transport-security@example.test")
    session.commit()
    monkeypatch.setattr(
        mcp_server_module,
        "SessionLocal",
        sessionmaker(bind=session.get_bind(), expire_on_commit=False),
    )
    authorization = f"Bearer {issue_access_token(user.id)}"
    app = create_app()

    with TestClient(app, base_url="http://allowed.example.test") as client:
        allowed = client.get(
            "/mcp",
            headers={
                "Authorization": authorization,
                "Origin": "https://ui.example.test",
                "MCP-Protocol-Version": "2026-01-01",
            },
        )
        bad_host = client.get(
            "/mcp",
            headers={
                "Authorization": authorization,
                "Host": "blocked.example.test",
                "Origin": "https://ui.example.test",
                "MCP-Protocol-Version": "2026-01-01",
            },
        )
        bad_origin = client.get(
            "/mcp",
            headers={
                "Authorization": authorization,
                "Origin": "https://blocked.example.test",
                "MCP-Protocol-Version": "2026-01-01",
            },
        )

    assert allowed.status_code not in {401, 403, 421}
    assert bad_host.status_code == 421
    assert bad_origin.status_code == 403


def test_mcp_verifies_bearer_and_publishes_typed_tools(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = _new_user(session, "mcp-user@example.test")
    session.commit()
    monkeypatch.setattr(
        mcp_server_module,
        "SessionLocal",
        sessionmaker(bind=session.get_bind(), expire_on_commit=False),
    )
    token = issue_access_token(user.id)

    verified = asyncio.run(JwtTokenVerifier().verify_token(token))
    tools = asyncio.run(create_mcp_server().list_tools())
    tools_by_name = {tool.name: tool for tool in tools}

    assert verified is not None
    assert verified.subject == user.id
    assert verified.resource == "http://127.0.0.1:8000/mcp"
    assert set(tools_by_name) == {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }
    assert {
        "confirmation_id",
        "user_confirmed",
    } <= set(tools_by_name["place_order"].input_schema["required"])
    assert "max_total" in tools_by_name["add_to_cart"].input_schema["properties"]
    assert "remove" in tools_by_name["add_to_cart"].input_schema["properties"]
    assert "max_total" in tools_by_name["preview_order"].input_schema["properties"]
    assert {
        "cuisine",
        "dish_query",
        "max_price",
        "max_delivery_eta",
    } <= set(tools_by_name["search_restaurants"].input_schema["properties"])
    assert {
        "dish_query",
        "max_price",
        "veg_type",
    } <= set(tools_by_name["get_menu"].input_schema["properties"])
    assert (
        "description"
        not in tools_by_name["search_restaurants"]
        .output_schema["$defs"]["McpRestaurantResponse"]["properties"]
    )
    assert (
        "description"
        not in tools_by_name["get_menu"]
        .output_schema["$defs"]["McpMenuRestaurantResponse"]["properties"]
    )
    assert "items" in tools_by_name["view_cart"].output_schema["properties"]


def test_eval_token_contract_creates_fresh_profile_users(session: Session) -> None:
    payload = {
        "diet": "eggetarian",
        "allergens": ["peanuts", "groundnut"],
        "city": "Bengaluru",
        "budget": 500,
    }
    with _client(session) as client:
        first = client.post("/api/eval/token", json=payload)
        second = client.post("/api/eval/token", json=payload)

    assert first.status_code == 200
    assert set(first.json()) == {"token"}
    first_user_id = _user_id_from_token(first.json()["token"])
    second_user_id = _user_id_from_token(second.json()["token"])
    assert first_user_id != second_user_id

    user = session.get(User, first_user_id)
    assert user is not None
    assert user.diet is Diet.eggetarian
    assert user.allergens == ["peanut"]
    assert user.city == "Bengaluru"
    assert user.default_budget == 500


def test_city_directory_uses_distinct_database_cities(session: Session) -> None:
    with _client(session) as client:
        response = client.get("/api/cities")

    expected = sorted(
        session.scalars(select(Restaurant.city).distinct()).all()
    )
    assert response.status_code == 200
    assert response.json() == expected


def test_signup_login_and_profile_use_bearer_token(session: Session) -> None:
    with _client(session) as client:
        signup = client.post(
            "/api/auth/signup",
            json={
                "email": "  Alice@Example.Test ",
                "password": "correct horse battery staple",
                "address": "1 Test Road",
                "city": "Bengaluru",
                "diet": "jain",
                "allergens": ["peanut", "-", " NONE ", " "],
                "default_budget": 650,
            },
        )
        assert signup.status_code == 200
        token = signup.json()["token"]
        profile = client.get(
            "/api/profile", headers={"Authorization": f"Bearer {token}"}
        )
        updated_profile = client.patch(
            "/api/profile",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "address": "2 Test Road",
                "city": "Bangalore",
                "diet": "veg",
                "allergens": ["-", " none ", ""],
                "default_budget": 700,
            },
        )
        login = client.post(
            "/api/auth/login",
            json={
                "email": "alice@example.test",
                "password": "correct horse battery staple",
            },
        )
        wrong_password = client.post(
            "/api/auth/login",
            json={"email": "alice@example.test", "password": "not the password"},
        )

    user = session.query(User).filter_by(email="alice@example.test").one()
    assert user.password_hash is not None
    assert PASSWORD_HASHER.verify(
        "correct horse battery staple", user.password_hash
    )
    assert user.password_hash != "correct horse battery staple"
    assert profile.status_code == 200
    assert profile.json()["diet"] == "jain"
    assert profile.json()["allergens"] == ["peanut"]
    assert profile.json()["default_budget"] == 650
    assert updated_profile.status_code == 200
    assert updated_profile.json()["address"] == "2 Test Road"
    assert updated_profile.json()["city"] == "Bengaluru"
    assert updated_profile.json()["diet"] == "veg"
    assert updated_profile.json()["allergens"] == []
    assert updated_profile.json()["default_budget"] == 700
    assert login.status_code == 200
    assert wrong_password.status_code == 401


def test_existing_user_allergen_aliases_are_normalized_in_profile(
    session: Session,
) -> None:
    user = _new_user(session, "legacy-allergens@example.test")
    user.allergens = ["nuts", "lactose"]
    session.flush()
    headers = {"Authorization": f"Bearer {issue_access_token(user.id)}"}

    with _client(session) as client:
        response = client.get("/api/profile", headers=headers)

    assert response.status_code == 200
    assert response.json()["allergens"] == ["tree_nut", "peanut", "dairy"]


def test_signup_rejects_unknown_allergens_with_clear_error(
    session: Session,
) -> None:
    with _client(session) as client:
        response = client.post(
            "/api/auth/signup",
            json={
                "email": "unknown-allergen@example.test",
                "password": "correct horse battery staple",
                "diet": "veg",
                "allergens": ["pollen"],
                "default_budget": 500,
            },
        )

    assert response.status_code == 422
    assert response.json()["detail"].startswith("Unknown allergen 'pollen'")


def test_user_cannot_read_or_change_another_users_cart_or_order(
    session: Session,
) -> None:
    user_a = _new_user(session, "alice@example.test")
    user_b = _new_user(session, "bob@example.test")
    add_to_cart(session, user_b.id, "D0001")
    user_b_cart = view_cart(session, user_b.id)
    headers_a = {"Authorization": f"Bearer {issue_access_token(user_a.id)}"}

    with _client(session) as client:
        a_cart = client.get("/api/cart", headers=headers_a)
        remove_b_item = client.delete("/api/cart/items/D0001", headers=headers_a)
        add_a_item = client.post(
            "/api/cart/items",
            headers=headers_a,
            json={"dish_id": "D0005", "quantity": 1},
        )
        assert view_cart(session, user_b.id)["id"] == user_b_cart["id"]
        assert view_cart(session, user_b.id)["items"][0]["dish_id"] == "D0001"

        preview = preview_order(session, user_b.id)
        order_b = place_order(
            session,
            user_b.id,
            preview["confirmation_id"],
            user_confirmed=True,
        )
        read_b_order = client.get(
            f"/api/orders/{order_b['id']}", headers=headers_a
        )
        cancel_b_order = client.post(
            f"/api/orders/{order_b['id']}/cancel", headers=headers_a
        )
        advance_b_order = client.post(
            f"/api/orders/{order_b['id']}/simulate-next", headers=headers_a
        )

    assert a_cart.status_code == 200
    assert a_cart.json()["id"] != user_b_cart["id"]
    assert a_cart.json()["items"] == []
    assert remove_b_item.status_code == 404
    assert add_a_item.status_code == 200
    assert read_b_order.status_code == 404
    assert cancel_b_order.status_code == 404
    assert advance_b_order.status_code == 404
    assert track_order(session, user_b.id, order_b["id"])["status"] == "PLACED"
