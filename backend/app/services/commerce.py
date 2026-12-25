from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.db.models import (
    Cart,
    CartItem,
    CartStatus,
    Diet,
    Dish,
    Order,
    OrderApproval,
    OrderConfirmation,
    OrderItem,
    OrderStatus,
    Restaurant,
    User,
    VegType,
)
from app.services.cities import canonical_city
from app.services.errors import ConflictError, NotFoundError, ServiceError
from app.services.preferences import normalize_allergens

ORDER_PROGRESS = (
    OrderStatus.placed,
    OrderStatus.accepted,
    OrderStatus.preparing,
    OrderStatus.out_for_delivery,
    OrderStatus.delivered,
)
AVERAGE_TRAVEL_SPEED_KMH = 20
HIGH_VALUE_ORDER_THRESHOLD = 2000


def _get_user(session: Session, user_id: str) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found")
    return user


def _get_restaurant(session: Session, restaurant_id: str) -> Restaurant:
    restaurant = session.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise NotFoundError("Restaurant not found")
    return restaurant


def _get_active_cart(session: Session, user_id: str) -> Cart:
    _get_user(session, user_id)
    cart = session.scalar(
        select(Cart)
        .where(Cart.user_id == user_id, Cart.status == CartStatus.active)
        .options(selectinload(Cart.items).selectinload(CartItem.dish))
    )
    if cart is None:
        cart = Cart(user_id=user_id)
        session.add(cart)
        session.flush()
    return cart


def _assert_dish_allowed(user: User, dish: Dish) -> None:
    if user.diet == Diet.veg and dish.veg_type != VegType.veg:
        raise ServiceError("Dish is not allowed by the user's vegetarian diet")
    if user.diet == Diet.eggetarian and dish.veg_type == VegType.nonveg:
        raise ServiceError("Dish is not allowed by the user's eggetarian diet")
    if user.diet == Diet.jain and (
        dish.veg_type != VegType.veg or not dish.jain_friendly
    ):
        raise ServiceError("Dish is not Jain-friendly")

    restricted = {
        allergen.casefold() for allergen in normalize_allergens(user.allergens)
    }
    found = restricted.intersection(
        allergen.casefold() for allergen in dish.allergens
    )
    if found:
        raise ServiceError(
            f"Dish contains an allergen in the user's profile: {', '.join(sorted(found))}"
        )


def _cart_hash(cart: Cart) -> str:
    payload = {
        "cart_id": cart.id,
        "user_id": cart.user_id,
        "items": sorted(
            (item.dish_id, item.quantity, item.unit_price) for item in cart.items
        ),
    }
    return hashlib.sha256(
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _cart_subtotal(cart: Cart) -> int:
    return sum(item.quantity * item.unit_price for item in cart.items)


def _cart_restaurant_id(cart: Cart) -> str:
    restaurant_ids = {item.dish.restaurant_id for item in cart.items}
    if len(restaurant_ids) != 1:
        raise ConflictError("A cart must contain dishes from exactly one restaurant")
    return next(iter(restaurant_ids))


def _validate_cart(session: Session, user: User, cart: Cart) -> Restaurant:
    if not cart.items:
        raise ConflictError("Cart is empty")
    restaurant = _get_restaurant(session, _cart_restaurant_id(cart))
    if not restaurant.is_open:
        raise ConflictError("Restaurant is closed and cannot accept orders")
    for item in cart.items:
        _assert_dish_allowed(user, item.dish)
    return restaurant


def _void_confirmations(session: Session, cart_id: str) -> None:
    session.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.cart_id == cart_id,
            OrderConfirmation.used_at.is_(None),
        )
        .values(used_at=datetime.now(timezone.utc))
    )


def _distance_km(
    origin_latitude: float,
    origin_longitude: float,
    destination_latitude: float,
    destination_longitude: float,
) -> float:
    earth_radius_km = 6371.0088
    lat1, lat2 = math.radians(origin_latitude), math.radians(destination_latitude)
    delta_lat = lat2 - lat1
    delta_lng = math.radians(destination_longitude - origin_longitude)
    haversine = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lng / 2) ** 2
    )
    return 2 * earth_radius_km * math.asin(math.sqrt(min(1, haversine)))


def _city_center_coordinates(
    session: Session, city: str
) -> tuple[float, float]:
    latitude, longitude = session.execute(
        select(func.avg(Restaurant.latitude), func.avg(Restaurant.longitude)).where(
            Restaurant.city.ilike(city)
        )
    ).one()
    if latitude is None or longitude is None:
        raise ServiceError(
            "Delivery ETA filtering requires coordinates or a city with restaurant locations"
        )
    return float(latitude), float(longitude)


def search_restaurants(
    session: Session,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    veg_type: VegType | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_delivery_eta: int | None = None,
    dish_query: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> list[dict[str, Any]]:
    if (latitude is None) != (longitude is None):
        raise ServiceError("Latitude and longitude must be supplied together")
    city_filter = canonical_city(session, city)
    if max_delivery_eta is not None and latitude is None:
        if city_filter is None:
            raise ServiceError(
                "Delivery ETA filtering requires coordinates or a known city"
            )
        latitude, longitude = _city_center_coordinates(session, city_filter)

    statement = select(Restaurant).where(Restaurant.is_open.is_(True))
    if city is not None:
        if city_filter is None:
            return []
        statement = statement.where(Restaurant.city.ilike(city_filter))
    if cuisine is not None:
        statement = statement.where(Restaurant.cuisine.ilike(cuisine))
    if dish_query is not None and dish_query.strip():
        matching_restaurants = select(Dish.restaurant_id).where(
            Dish.name.ilike(f"%{dish_query.strip()}%")
        )
        statement = statement.where(Restaurant.id.in_(matching_restaurants))
    if min_rating is not None:
        statement = statement.where(Restaurant.rating >= min_rating)
    restaurants = session.scalars(statement.order_by(Restaurant.id)).all()

    results: list[dict[str, Any]] = []
    for restaurant in restaurants:
        dish_statement = select(Dish).where(Dish.restaurant_id == restaurant.id)
        if veg_type is not None:
            dish_statement = dish_statement.where(Dish.veg_type == veg_type)
        if max_price is not None:
            dish_statement = dish_statement.where(Dish.price <= max_price)
        if dish_query is not None and dish_query.strip():
            dish_statement = dish_statement.where(
                Dish.name.ilike(f"%{dish_query.strip()}%")
            )
        dishes = session.scalars(dish_statement).all()
        if (
            veg_type is not None
            or max_price is not None
            or (dish_query is not None and dish_query.strip())
        ) and not dishes:
            continue

        eta: int | None = None
        if latitude is not None and longitude is not None and dishes:
            travel_minutes = math.ceil(
                _distance_km(
                    latitude,
                    longitude,
                    float(restaurant.latitude),
                    float(restaurant.longitude),
                )
                / AVERAGE_TRAVEL_SPEED_KMH
                * 60
            )
            eta = min(dish.prep_minutes + travel_minutes for dish in dishes)
        if max_delivery_eta is not None and (eta is None or eta > max_delivery_eta):
            continue

        results.append(
            {
                "id": restaurant.id,
                "name": restaurant.name,
                "city": restaurant.city,
                "cuisine": restaurant.cuisine,
                "description": restaurant.description,
                "latitude": float(restaurant.latitude),
                "longitude": float(restaurant.longitude),
                "rating": float(restaurant.rating),
                "open_hours": restaurant.open_hours,
                "is_open": restaurant.is_open,
                "price_band": restaurant.price_band,
                "delivery_eta_minutes": eta,
            }
        )
    return results


def get_menu(
    session: Session,
    restaurant_id: str,
    *,
    veg_type: VegType | None = None,
    max_price: int | None = None,
    dish_query: str | None = None,
) -> dict[str, Any]:
    restaurant = _get_restaurant(session, restaurant_id)
    statement = select(Dish).where(Dish.restaurant_id == restaurant_id)
    if veg_type is not None:
        statement = statement.where(Dish.veg_type == veg_type)
    if max_price is not None:
        statement = statement.where(Dish.price <= max_price)
    if dish_query is not None and dish_query.strip():
        statement = statement.where(Dish.name.ilike(f"%{dish_query.strip()}%"))
    dishes = session.scalars(statement.order_by(Dish.id)).all()
    return {
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "description": restaurant.description,
            "is_open": restaurant.is_open,
        },
        "dishes": [
            {
                "id": dish.id,
                "restaurant_id": dish.restaurant_id,
                "name": dish.name,
                "veg_type": dish.veg_type.value,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": dish.allergens,
                "price": dish.price,
                "prep_minutes": dish.prep_minutes,
                "rating": float(dish.rating),
            }
            for dish in dishes
        ],
    }


def add_to_cart(
    session: Session,
    user_id: str,
    dish_id: str,
    quantity: int = 1,
    *,
    max_total: int | None = None,
    remove: bool = False,
) -> dict[str, Any]:
    if quantity < 1:
        raise ServiceError("Quantity must be at least one")
    if max_total is not None and max_total < 0:
        raise ServiceError("Maximum total cannot be negative")
    if remove:
        return remove_from_cart(session, user_id, dish_id)
    user = _get_user(session, user_id)
    dish = session.get(Dish, dish_id)
    if dish is None:
        raise NotFoundError("Dish not found")
    restaurant = _get_restaurant(session, dish.restaurant_id)
    if not restaurant.is_open:
        raise ConflictError("Restaurant is closed and cannot accept orders")
    _assert_dish_allowed(user, dish)

    cart = _get_active_cart(session, user_id)
    if cart.items and _cart_restaurant_id(cart) != restaurant.id:
        raise ConflictError("Remove the current restaurant's items before switching")
    projected_subtotal = _cart_subtotal(cart) + dish.price * quantity
    if max_total is not None and projected_subtotal > max_total:
        raise ConflictError("Cart would exceed the requested maximum total")

    existing_item = next((item for item in cart.items if item.dish_id == dish_id), None)
    if existing_item is None:
        cart.items.append(CartItem(dish=dish, quantity=quantity, unit_price=dish.price))
    else:
        existing_item.quantity += quantity
    _void_confirmations(session, cart.id)
    session.flush()
    return view_cart(session, user_id)


def remove_from_cart(session: Session, user_id: str, dish_id: str) -> dict[str, Any]:
    cart = _get_active_cart(session, user_id)
    item = next((item for item in cart.items if item.dish_id == dish_id), None)
    if item is None:
        raise NotFoundError("Dish is not in the active cart")
    cart.items.remove(item)
    _void_confirmations(session, cart.id)
    session.flush()
    return view_cart(session, user_id)


def view_cart(session: Session, user_id: str) -> dict[str, Any]:
    cart = _get_active_cart(session, user_id)
    return {
        "id": cart.id,
        "user_id": cart.user_id,
        "status": cart.status.value,
        "items": [
            {
                "dish_id": item.dish_id,
                "name": item.dish.name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "line_total": item.quantity * item.unit_price,
            }
            for item in cart.items
        ],
        "subtotal": _cart_subtotal(cart),
    }


def preview_order(
    session: Session,
    user_id: str,
    *,
    confirmation_ttl_seconds: int = 300,
    max_total: int | None = None,
) -> dict[str, Any]:
    user = _get_user(session, user_id)
    cart = _get_active_cart(session, user_id)
    restaurant = _validate_cart(session, user, cart)
    if max_total is not None and _cart_subtotal(cart) > max_total:
        raise ConflictError("Cart exceeds the requested maximum total")
    now = datetime.now(timezone.utc)
    _void_confirmations(session, cart.id)
    confirmation = OrderConfirmation(
        user_id=user_id,
        cart_id=cart.id,
        cart_hash=_cart_hash(cart),
        expires_at=now + timedelta(seconds=confirmation_ttl_seconds),
    )
    session.add(confirmation)
    session.flush()
    return {
        **view_cart(session, user_id),
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "confirmation_id": confirmation.id,
        "confirmation_expires_at": confirmation.expires_at,
    }


def _validated_order_confirmation(
    session: Session, user_id: str, confirmation_id: str
) -> tuple[User, Cart, OrderConfirmation, Restaurant, int]:
    user = _get_user(session, user_id)
    cart = _get_active_cart(session, user_id)
    confirmation = session.scalar(
        select(OrderConfirmation).where(
            OrderConfirmation.id == confirmation_id,
            OrderConfirmation.user_id == user_id,
            OrderConfirmation.cart_id == cart.id,
        )
    )
    if confirmation is None:
        raise ConflictError("Confirmation is invalid for this user or cart")

    now = datetime.now(timezone.utc)
    expires_at = confirmation.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if confirmation.used_at is not None or expires_at <= now:
        raise ConflictError("Confirmation has expired or has already been used")

    restaurant = _validate_cart(session, user, cart)
    cart_hash = _cart_hash(cart)
    if confirmation.cart_hash != cart_hash:
        raise ConflictError("Cart changed after preview; preview it again")

    return user, cart, confirmation, restaurant, _cart_subtotal(cart)


def place_order(
    session: Session,
    user_id: str,
    confirmation_id: str,
    *,
    user_confirmed: bool,
    high_value_confirmed: bool = False,
) -> dict[str, Any]:
    if not user_confirmed:
        raise ConflictError("Explicit user confirmation is required")
    _, cart, confirmation, restaurant, subtotal = _validated_order_confirmation(
        session, user_id, confirmation_id
    )
    now = datetime.now(timezone.utc)
    approval = session.get(OrderApproval, confirmation.id)
    if subtotal > HIGH_VALUE_ORDER_THRESHOLD:
        if approval is None:
            if high_value_confirmed:
                raise ConflictError(
                    "A second confirmation cannot be supplied before the first"
                )
            approval = OrderApproval(
                confirmation_id=confirmation.id,
                user_confirmed_at=now,
            )
            session.add(approval)
            session.flush()
            return {
                "status": "AWAITING_HIGH_VALUE_CONFIRMATION",
                "confirmation_id": confirmation.id,
                "subtotal": subtotal,
                "total": subtotal,
                "requires_high_value_confirmation": True,
            }
        if approval.user_confirmed_at is None:
            raise ConflictError("Explicit user confirmation is required")
        if not high_value_confirmed:
            return {
                "status": "AWAITING_HIGH_VALUE_CONFIRMATION",
                "confirmation_id": confirmation.id,
                "subtotal": subtotal,
                "total": subtotal,
                "requires_high_value_confirmation": True,
            }
        approval.high_value_confirmed_at = now
    else:
        if high_value_confirmed:
            raise ConflictError(
                "A second confirmation is only required for orders over ₹2,000"
            )
        if approval is None:
            session.add(
                OrderApproval(
                    confirmation_id=confirmation.id,
                    user_confirmed_at=now,
                )
            )

    cart_hash = _cart_hash(cart)
    consumed = session.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.id == confirmation.id,
            OrderConfirmation.user_id == user_id,
            OrderConfirmation.cart_id == cart.id,
            OrderConfirmation.cart_hash == cart_hash,
            OrderConfirmation.used_at.is_(None),
            OrderConfirmation.expires_at > now,
        )
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    if consumed.rowcount != 1:
        raise ConflictError("Confirmation has expired or has already been used")

    order = Order(
        user_id=user_id,
        cart_id=cart.id,
        status=OrderStatus.placed,
        subtotal=subtotal,
        total=subtotal,
        items=[
            OrderItem(
                dish_id=item.dish_id,
                dish_name=item.dish.name,
                quantity=item.quantity,
                unit_price=item.unit_price,
            )
            for item in cart.items
        ],
    )
    cart.status = CartStatus.checked_out
    session.add(order)
    session.flush()
    return _order_dict(order, restaurant.name)


def _owned_order(session: Session, user_id: str, order_id: str) -> Order:
    order = session.scalar(
        select(Order)
        .where(Order.id == order_id, Order.user_id == user_id)
        .options(selectinload(Order.items))
    )
    if order is None:
        raise NotFoundError("Order not found")
    return order


def _order_dict(order: Order, restaurant_name: str | None = None) -> dict[str, Any]:
    return {
        "id": order.id,
        "user_id": order.user_id,
        "status": order.status.value,
        "restaurant_name": restaurant_name,
        "items": [
            {
                "dish_id": item.dish_id,
                "name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
            }
            for item in order.items
        ],
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "total": order.total,
        "created_at": order.created_at,
        "updated_at": order.updated_at,
    }


def track_order(session: Session, user_id: str, order_id: str) -> dict[str, Any]:
    order = _owned_order(session, user_id, order_id)
    return _order_dict(order)


def advance_order_status(
    session: Session, user_id: str, order_id: str
) -> dict[str, Any]:
    order = _owned_order(session, user_id, order_id)
    current_index = (
        ORDER_PROGRESS.index(order.status)
        if order.status in ORDER_PROGRESS
        else -1
    )
    if 0 <= current_index < len(ORDER_PROGRESS) - 1:
        order.status = ORDER_PROGRESS[current_index + 1]
        order.updated_at = datetime.now(timezone.utc)
        session.flush()
    return _order_dict(order)


def cancel_order(session: Session, user_id: str, order_id: str) -> dict[str, Any]:
    order = _owned_order(session, user_id, order_id)
    if order.status not in {OrderStatus.placed, OrderStatus.accepted}:
        raise ConflictError("Order can no longer be cancelled")
    order.status = OrderStatus.cancelled
    order.updated_at = datetime.now(timezone.utc)
    session.flush()
    return _order_dict(order)
