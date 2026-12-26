"""Restaurant, menu, and dish search schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

VegType = Literal["veg", "egg", "nonveg"]


class RestaurantSummary(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str | None
    lat: float | None
    lng: float | None
    rating: float | None
    open_hours: str | None
    is_open: bool
    price_band: int | None


class RestaurantListResponse(BaseModel):
    items: list[RestaurantSummary]
    total: int
    limit: int
    offset: int


class DishResponse(BaseModel):
    id: str
    restaurant_id: str
    restaurant_name: str | None = None
    restaurant_city: str | None = None
    restaurant_is_open: bool | None = None
    name: str
    veg_type: VegType
    jain_friendly: bool
    spice_level: int | None
    allergen_info_known: bool = Field(
        description="False means allergen data is missing/unknown and MUST NOT be treated as allergen-free."
    )
    allergens: list[str] | None = Field(
        description="List of declared allergens, [] if explicitly none declared, or null if unknown."
    )
    price: int = Field(ge=0, description="Authoritative unit price in INR (rupees).")
    prep_minutes: int | None
    rating: float | None
    ingredients: list[str] | None = Field(
        default=None,
        description="Not supplied in the competition dataset; always null unless sourced explicitly.",
    )


class RestaurantMenuResponse(BaseModel):
    restaurant: RestaurantSummary
    items: list[DishResponse]
    total: int


class DishSearchResponse(BaseModel):
    items: list[DishResponse]
    total: int
    limit: int
    offset: int
    excluded_unknown_allergen_count: int = Field(
        default=0,
        description="Number of matching dishes conservatively excluded because allergen info was unknown.",
    )
    ingredients_data_available: bool = Field(
        default=False,
        description="False because the dataset does not provide structured ingredient lists; ingredient filter matches dish names only.",
    )
