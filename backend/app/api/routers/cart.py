"""Per-user shopping cart routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import get_app_settings, get_current_user
from app.core.config import Settings
from app.schemas.cart import AddToCartRequest, CartResponse, UpdateCartItemRequest
from app.services import cart_service

router = APIRouter(prefix="/api/v1/cart", tags=["Cart"])


@router.get("", response_model=CartResponse)
def get_cart(
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    return cart_service.get_cart(settings.db_path, settings, current_user["id"])


@router.post("/items", response_model=CartResponse)
def add_item_to_cart(
    payload: AddToCartRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    return cart_service.add_to_cart(
        settings.db_path,
        settings,
        current_user["id"],
        dish_id=payload.dish_id,
        quantity=payload.quantity,
        replace_cart=payload.replace_cart,
    )


@router.patch("/items/{dish_id}", response_model=CartResponse)
def update_cart_item(
    dish_id: str,
    payload: UpdateCartItemRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    return cart_service.update_cart_item(
        settings.db_path,
        settings,
        current_user["id"],
        dish_id=dish_id,
        quantity=payload.quantity,
    )


@router.delete("/items/{dish_id}", response_model=CartResponse)
def remove_item_from_cart(
    dish_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    return cart_service.remove_from_cart(
        settings.db_path,
        settings,
        current_user["id"],
        dish_id=dish_id,
    )


@router.delete("", response_model=CartResponse)
def clear_cart(
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    return cart_service.clear_cart(settings.db_path, settings, current_user["id"])
