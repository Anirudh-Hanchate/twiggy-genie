"""Checkout validation, order creation, history, and status simulation routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status

from app.api.deps import get_app_settings, get_current_user
from app.core.config import Settings
from app.schemas.orders import (
    OrderListResponse,
    OrderResponse,
    PlaceOrderRequest,
    PrepareOrderRequest,
    PrepareOrderResponse,
)
from app.services import order_service

router = APIRouter(prefix="/api/v1/orders", tags=["Orders"])


@router.post(
    "/prepare",
    response_model=PrepareOrderResponse,
    summary="Validate cart, compute authoritative charges & ETA, and issue a confirmation token",
)
def prepare_order(
    payload: PrepareOrderRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    return order_service.prepare_order(
        settings.db_path,
        settings,
        current_user["id"],
        address_id=payload.address_id,
    )


@router.post(
    "",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Place an order using an explicit confirmation token",
)
def place_order(
    payload: PlaceOrderRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    return order_service.place_order(
        settings.db_path,
        settings,
        current_user["id"],
        confirmation_token=payload.confirmation_token,
        confirmed=payload.confirmed,
        high_value_confirmed=payload.high_value_confirmed,
    )


@router.get("", response_model=OrderListResponse)
def list_orders(
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    return order_service.list_orders(settings.db_path, current_user["id"])


@router.get("/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    return order_service.get_order(settings.db_path, current_user["id"], order_id)


@router.post(
    "/{order_id}/advance-status",
    response_model=OrderResponse,
    summary="Simulate the next realistic order status transition",
)
def advance_order_status(
    order_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    return order_service.advance_order_status(settings.db_path, current_user["id"], order_id)


@router.post("/{order_id}/cancel", response_model=OrderResponse)
def cancel_order(
    order_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    return order_service.cancel_order(settings.db_path, current_user["id"], order_id)
