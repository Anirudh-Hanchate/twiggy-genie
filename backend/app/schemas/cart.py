"""Shopping cart request and response schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class AddToCartRequest(BaseModel):
    dish_id: str = Field(..., min_length=1, max_length=64)
    quantity: int = Field(default=1, ge=1, le=50)
    replace_cart: bool = Field(
        default=False,
        description="If true, clears the existing cart when adding a dish from a different restaurant.",
    )


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(..., ge=1, le=50)


class CartItemResponse(BaseModel):
    dish_id: str
    dish_name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int | None
    unit_price: int = Field(ge=0, description="Authoritative DB price in INR.")
    quantity: int = Field(ge=1)
    line_total: int = Field(ge=0)
    prep_minutes: int | None
    allergen_info_known: bool
    allergens: list[str] | None


class CartCharges(BaseModel):
    subtotal: int = Field(ge=0)
    delivery_fee: int = Field(ge=0)
    tax: int = Field(ge=0)
    total_amount: int = Field(ge=0)
    free_delivery_threshold: int
    tax_rate: float


class CartResponse(BaseModel):
    cart_id: str
    restaurant_id: str | None
    restaurant_name: str | None
    restaurant_is_open: bool | None
    items: list[CartItemResponse]
    item_count: int
    charges: CartCharges
    allergens_present: list[str]
    has_unknown_allergens: bool
    updated_at: str
