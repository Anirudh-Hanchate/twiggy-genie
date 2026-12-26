"""Restaurant, menu, and dish search routes."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_app_settings
from app.core.config import Settings
from app.schemas.catalog import (
    DishResponse,
    DishSearchResponse,
    RestaurantListResponse,
    RestaurantMenuResponse,
    RestaurantSummary,
)
from app.services import catalog_service

router = APIRouter(prefix="/api/v1", tags=["Catalog"])


def _split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


@router.get("/restaurants", response_model=RestaurantListResponse)
def list_restaurants(
    city: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    open_only: bool = Query(default=False),
    max_price_band: int | None = Query(default=None, ge=1, le=4),
    min_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    q: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=120),
    offset: int = Query(default=0, ge=0),
    settings: Settings = Depends(get_app_settings),
):
    return catalog_service.list_restaurants(
        settings.db_path,
        city=city,
        cuisine=cuisine,
        open_only=open_only,
        max_price_band=max_price_band,
        min_rating=min_rating,
        q=q,
        limit=limit,
        offset=offset,
    )


@router.get("/restaurants/{restaurant_id}", response_model=RestaurantSummary)
def get_restaurant(
    restaurant_id: str,
    settings: Settings = Depends(get_app_settings),
):
    return catalog_service.get_restaurant(settings.db_path, restaurant_id)


@router.get("/restaurants/{restaurant_id}/menu", response_model=RestaurantMenuResponse)
def get_restaurant_menu(
    restaurant_id: str,
    veg_type: Literal["veg", "egg", "nonveg"] | None = Query(default=None),
    jain_friendly: bool | None = Query(default=None),
    exclude_allergens: str | None = Query(
        default=None,
        description="Comma-separated allergens to exclude (e.g. peanut,dairy). Dishes with unknown allergen info are conservatively excluded.",
    ),
    max_price: int | None = Query(default=None, ge=0),
    settings: Settings = Depends(get_app_settings),
):
    return catalog_service.get_restaurant_menu(
        settings.db_path,
        restaurant_id,
        veg_type=veg_type,
        jain_friendly=jain_friendly,
        exclude_allergens=_split_csv(exclude_allergens),
        max_price=max_price,
    )


@router.get("/dishes/search", response_model=DishSearchResponse)
def search_dishes(
    q: str | None = Query(default=None),
    ingredient: str | None = Query(
        default=None,
        description="Matches dish name only because the dataset has no structured ingredients list.",
    ),
    restaurant_id: str | None = Query(default=None),
    city: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    veg_type: Literal["veg", "egg", "nonveg"] | None = Query(default=None),
    jain_friendly: bool | None = Query(default=None),
    exclude_allergens: str | None = Query(
        default=None,
        description="Comma-separated allergens to exclude. Unknown allergen info is never treated as safe.",
    ),
    min_price: int | None = Query(default=None, ge=0),
    max_price: int | None = Query(default=None, ge=0),
    spice_min: int | None = Query(default=None, ge=0, le=5),
    spice_max: int | None = Query(default=None, ge=0, le=5),
    max_prep_minutes: int | None = Query(default=None, ge=0),
    open_only: bool = Query(default=False),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    settings: Settings = Depends(get_app_settings),
):
    return catalog_service.search_dishes(
        settings.db_path,
        q=q,
        ingredient=ingredient,
        restaurant_id=restaurant_id,
        city=city,
        cuisine=cuisine,
        veg_type=veg_type,
        jain_friendly=jain_friendly,
        exclude_allergens=_split_csv(exclude_allergens),
        min_price=min_price,
        max_price=max_price,
        spice_min=spice_min,
        spice_max=spice_max,
        max_prep_minutes=max_prep_minutes,
        open_only=open_only,
        limit=limit,
        offset=offset,
    )


@router.get("/dishes/{dish_id}", response_model=DishResponse)
def get_dish(
    dish_id: str,
    settings: Settings = Depends(get_app_settings),
):
    return catalog_service.get_dish(settings.db_path, dish_id)
