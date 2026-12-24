from fastapi import APIRouter, Query

from app.api.dependencies import CurrentUser, DbSession
from app.api.schemas import (
    CartItemRequest,
    CartResponse,
    OrderApprovalResponse,
    OrderConfirmationRequest,
    OrderPreviewResponse,
    OrderResponse,
    PlaceOrderRequest,
    RestaurantMenuResponse,
    RestaurantResponse,
)
from app.db.models import VegType
from app.services import commerce

router = APIRouter(prefix="/api")


@router.get("/restaurants", response_model=list[RestaurantResponse])
def search_restaurant_endpoint(
    session: DbSession,
    city: str | None = None,
    cuisine: str | None = None,
    veg_type: VegType | None = None,
    max_price: int | None = Query(default=None, ge=0),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_delivery_eta: int | None = Query(default=None, ge=0),
    latitude: float | None = Query(default=None, ge=-90, le=90),
    longitude: float | None = Query(default=None, ge=-180, le=180),
) -> list[RestaurantResponse]:
    return commerce.search_restaurants(
        session,
        city=city,
        cuisine=cuisine,
        veg_type=veg_type,
        max_price=max_price,
        min_rating=min_rating,
        max_delivery_eta=max_delivery_eta,
        latitude=latitude,
        longitude=longitude,
    )


@router.get("/restaurants/{restaurant_id}/menu", response_model=RestaurantMenuResponse)
def get_menu_endpoint(
    restaurant_id: str,
    session: DbSession,
    veg_type: VegType | None = None,
    max_price: int | None = Query(default=None, ge=0),
) -> RestaurantMenuResponse:
    return commerce.get_menu(
        session, restaurant_id, veg_type=veg_type, max_price=max_price
    )


@router.get("/cart", response_model=CartResponse)
def view_cart_endpoint(user: CurrentUser, session: DbSession) -> CartResponse:
    return commerce.view_cart(session, user.id)


@router.post("/cart/items", response_model=CartResponse)
def add_to_cart_endpoint(
    payload: CartItemRequest,
    user: CurrentUser,
    session: DbSession,
) -> CartResponse:
    return commerce.add_to_cart(
        session, user.id, payload.dish_id, quantity=payload.quantity
    )


@router.delete("/cart/items/{dish_id}", response_model=CartResponse)
def remove_from_cart_endpoint(
    dish_id: str, user: CurrentUser, session: DbSession
) -> CartResponse:
    return commerce.remove_from_cart(session, user.id, dish_id)


@router.post("/cart/preview", response_model=OrderPreviewResponse)
def preview_order_endpoint(
    user: CurrentUser, session: DbSession
) -> OrderPreviewResponse:
    return commerce.preview_order(session, user.id)


@router.post("/orders", response_model=OrderResponse)
def place_order_endpoint(
    payload: PlaceOrderRequest,
    user: CurrentUser,
    session: DbSession,
) -> OrderResponse:
    return commerce.place_order(session, user.id, payload.confirmation_id)


@router.post("/orders/confirm", response_model=OrderApprovalResponse)
def confirm_order_endpoint(
    payload: OrderConfirmationRequest,
    user: CurrentUser,
    session: DbSession,
) -> OrderApprovalResponse:
    return commerce.confirm_order(session, user.id, payload.confirmation_id)


@router.post("/orders/confirm-high-value", response_model=OrderApprovalResponse)
def confirm_high_value_order_endpoint(
    payload: OrderConfirmationRequest,
    user: CurrentUser,
    session: DbSession,
) -> OrderApprovalResponse:
    return commerce.confirm_high_value_order(
        session, user.id, payload.confirmation_id
    )


@router.get("/orders/{order_id}", response_model=OrderResponse)
def track_order_endpoint(
    order_id: str, user: CurrentUser, session: DbSession
) -> OrderResponse:
    return commerce.track_order(session, user.id, order_id)


@router.post("/orders/{order_id}/cancel", response_model=OrderResponse)
def cancel_order_endpoint(
    order_id: str, user: CurrentUser, session: DbSession
) -> OrderResponse:
    return commerce.cancel_order(session, user.id, order_id)


@router.post("/orders/{order_id}/simulate-next", response_model=OrderResponse)
def advance_order_endpoint(
    order_id: str, user: CurrentUser, session: DbSession
) -> OrderResponse:
    return commerce.advance_order_status(session, user.id, order_id)
