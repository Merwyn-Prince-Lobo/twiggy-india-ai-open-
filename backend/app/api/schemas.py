from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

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


class McpRestaurantResponse(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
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


class MenuRestaurantResponse(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    is_open: bool


class RestaurantMenuResponse(BaseModel):
    restaurant: MenuRestaurantResponse
    dishes: list[DishResponse]


class McpMenuRestaurantResponse(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    is_open: bool


class McpRestaurantMenuResponse(BaseModel):
    restaurant: McpMenuRestaurantResponse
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
    user_confirmed: bool
    high_value_confirmed: bool = False


class GenieChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None


class TokenResponse(BaseModel):
    token: str


class EvalTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    diet: Diet
    allergens: list[str]
    city: str = Field(min_length=1)
    budget: int = Field(ge=0)


class UserRegistrationRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=1024)
    address: str | None = None
    city: str | None = None
    diet: Diet = Diet.veg
    allergens: list[str] = Field(default_factory=list)
    default_budget: int = Field(default=500, ge=0)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)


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


class HighValueConfirmationRequiredResponse(BaseModel):
    status: Literal["AWAITING_HIGH_VALUE_CONFIRMATION"]
    confirmation_id: str
    subtotal: int
    total: int
    requires_high_value_confirmation: Literal[True]


OrderPlacementResponse = OrderResponse | HighValueConfirmationRequiredResponse


class UserProfileResponse(BaseModel):
    id: str
    email: str | None
    address: str | None
    city: str | None
    diet: Diet
    allergens: list[str]
    default_budget: int


class UserProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    address: str | None = None
    city: str | None = None
    diet: Diet | None = None
    allergens: list[str] | None = None
    default_budget: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def require_update_fields(self) -> UserProfileUpdateRequest:
        if not self.model_fields_set:
            raise ValueError("At least one profile field must be provided")
        for field in ("diet", "allergens", "default_budget"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self
