from fastapi import APIRouter, Query

from app.api.dependencies import CurrentUser, DbSession
from app.api.schemas import (
    CartItemRequest,
    CartResponse,
    HighValueConfirmationRequiredResponse,
    OrderPlacementResponse,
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
    dish_query: str | None = Query(default=None, min_length=1, max_length=100),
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
        dish_query=dish_query,
        latitude=latitude,
        longitude=longitude,
    )


@router.get("/restaurants/{restaurant_id}/menu", response_model=RestaurantMenuResponse)
def get_menu_endpoint(
    restaurant_id: str,
    session: DbSession,
    veg_type: VegType | None = None,
    max_price: int | None = Query(default=None, ge=0),
    dish_query: str | None = Query(default=None, min_length=1, max_length=100),
) -> RestaurantMenuResponse:
    return commerce.get_menu(
        session,
        restaurant_id,
        veg_type=veg_type,
        max_price=max_price,
        dish_query=dish_query,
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


@router.post("/orders", response_model=OrderPlacementResponse)
def place_order_endpoint(
    payload: PlaceOrderRequest,
    user: CurrentUser,
    session: DbSession,
) -> OrderPlacementResponse:
    result = commerce.place_order(
        session,
        user.id,
        payload.confirmation_id,
        user_confirmed=payload.user_confirmed,
        high_value_confirmed=payload.high_value_confirmed,
    )
    if result["status"] == "AWAITING_HIGH_VALUE_CONFIRMATION":
        return HighValueConfirmationRequiredResponse.model_validate(result)
    return OrderResponse.model_validate(result)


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
