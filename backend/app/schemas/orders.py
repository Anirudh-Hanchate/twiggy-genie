"""Checkout validation, order creation, history, and status simulation schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.cart import CartCharges

OrderStatus = Literal[
    "confirmed",
    "preparing",
    "out_for_delivery",
    "delivered",
    "cancelled",
]


class PrepareOrderRequest(BaseModel):
    address_id: str | None = Field(
        default=None,
        description="Optional saved address ID used to compute real Haversine delivery ETA.",
    )


class PrepareOrderResponse(BaseModel):
    confirmation_token: str
    expires_at: str
    restaurant_id: str
    restaurant_name: str
    item_count: int
    items: list[dict]
    charges: CartCharges
    delivery_address_text: str | None
    eta_minutes: int | None = Field(
        description="Prep time + estimated travel time from coordinates, or null if address coordinates are unavailable."
    )
    eta_basis: str
    allergen_warnings: list[str]
    requires_high_value_confirm: bool
    high_value_threshold: int


class PlaceOrderRequest(BaseModel):
    confirmation_token: str = Field(..., min_length=10, max_length=256)
    confirmed: bool = Field(
        ...,
        description="Must be explicitly true to place the order.",
    )
    high_value_confirmed: bool = Field(
        default=False,
        description="Must be explicitly true when total_amount exceeds the high-value threshold (INR 2000).",
    )


class OrderItemResponse(BaseModel):
    dish_id: str
    dish_name: str
    unit_price: int = Field(ge=0)
    quantity: int = Field(ge=1)
    line_total: int = Field(ge=0)
    allergen_info_known: bool
    allergens: list[str] | None


class OrderResponse(BaseModel):
    id: str
    restaurant_id: str
    restaurant_name: str | None
    status: OrderStatus
    allowed_next_statuses: list[OrderStatus]
    delivery_address_text: str | None
    delivery_lat: float | None
    delivery_lng: float | None
    subtotal: int = Field(ge=0)
    delivery_fee: int = Field(ge=0)
    tax: int = Field(ge=0)
    total_amount: int = Field(ge=0)
    eta_minutes: int | None
    eta_basis: str | None
    items: list[OrderItemResponse]
    created_at: str
    status_updated_at: str


class OrderListResponse(BaseModel):
    items: list[OrderResponse]
    total: int
