from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.db.models import Diet, VegType


class RestaurantResponse(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    latitude: float
    longitude: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    delivery_eta_minutes: int | None


class DishResponse(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: VegType
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float


class RestaurantMenuResponse(BaseModel):
    restaurant: dict[str, str | bool]
    dishes: list[DishResponse]


class CartItemRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=99)


class CartItemResponse(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int


class CartResponse(BaseModel):
    id: str
    user_id: str
    status: str
    items: list[CartItemResponse]
    subtotal: int


class OrderPreviewResponse(CartResponse):
    restaurant_id: str
    restaurant_name: str
    confirmation_id: str
    confirmation_expires_at: datetime


class PlaceOrderRequest(BaseModel):
    confirmation_id: str


class OrderItemResponse(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    status: str
    restaurant_name: str | None = None
    items: list[OrderItemResponse]
    subtotal: int
    delivery_fee: int
    total: int
    created_at: datetime
    updated_at: datetime


class UserProfileResponse(BaseModel):
    id: str
    email: str | None
    address: str | None
    city: str | None
    diet: Diet
    allergens: list[str]
    default_budget: int
