"""Shared catalog services: restaurants, menus, dish search, and conservative allergen filtering."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from app.core.errors import NotFoundError
from app.db.connection import connect


def _row_to_restaurant(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "city": row["city"],
        "cuisine": row["cuisine"],
        "description": row["description"],
        "lat": row["lat"],
        "lng": row["lng"],
        "rating": row["rating"],
        "open_hours": row["open_hours"],
        "is_open": bool(row["is_open"]),
        "price_band": row["price_band"],
    }


def _fetch_allergens_map(conn: sqlite3.Connection, dish_ids: list[str]) -> dict[str, list[str]]:
    if not dish_ids:
        return {}
    placeholders = ",".join("?" for _ in dish_ids)
    rows = conn.execute(
        f"""
        SELECT dish_id, allergen_code
        FROM dish_allergens
        WHERE dish_id IN ({placeholders})
        ORDER BY allergen_code ASC
        """,
        dish_ids,
    ).fetchall()
    result: dict[str, list[str]] = {}
    for row in rows:
        result.setdefault(row["dish_id"], []).append(row["allergen_code"])
    return result


def _row_to_dish(row: sqlite3.Row, allergens_map: dict[str, list[str]]) -> dict[str, Any]:
    known = bool(row["allergen_info_known"])
    keys = row.keys()
    return {
        "id": row["id"],
        "restaurant_id": row["restaurant_id"],
        "restaurant_name": row["restaurant_name"] if "restaurant_name" in keys else None,
        "restaurant_city": row["restaurant_city"] if "restaurant_city" in keys else None,
        "restaurant_is_open": bool(row["restaurant_is_open"]) if "restaurant_is_open" in keys else None,
        "name": row["name"],
        "veg_type": row["veg_type"],
        "jain_friendly": bool(row["jain_friendly"]),
        "spice_level": row["spice_level"],
        "allergen_info_known": known,
        # Never return [] when allergen info is unknown! Return None explicitly.
        "allergens": allergens_map.get(row["id"], []) if known else None,
        "price": row["price"],
        "prep_minutes": row["prep_minutes"],
        "rating": row["rating"],
        "ingredients": None,
    }


def list_restaurants(
    db_path: Path | str,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    open_only: bool = False,
    max_price_band: int | None = None,
    min_rating: float | None = None,
    q: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    clauses: list[str] = []
    params: list[Any] = []

    if city:
        clauses.append("LOWER(city) = LOWER(?)")
        params.append(city.strip())
    if cuisine:
        clauses.append("LOWER(cuisine) LIKE LOWER(?)")
        params.append(f"%{cuisine.strip()}%")
    if open_only:
        clauses.append("is_open = 1")
    if max_price_band is not None:
        clauses.append("price_band <= ?")
        params.append(max_price_band)
    if min_rating is not None:
        clauses.append("rating >= ?")
        params.append(min_rating)
    if q:
        like = f"%{q.strip()}%"
        clauses.append("(LOWER(name) LIKE LOWER(?) OR LOWER(cuisine) LIKE LOWER(?) OR LOWER(description) LIKE LOWER(?))")
        params.extend([like, like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    with connect(db_path) as conn:
        total = conn.execute(
            f"SELECT COUNT(*) FROM restaurants {where_sql}", params
        ).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT * FROM restaurants
            {where_sql}
            ORDER BY rating DESC, name ASC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()

    return {
        "items": [_row_to_restaurant(r) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def get_restaurant(db_path: Path | str, restaurant_id: str) -> dict[str, Any]:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM restaurants WHERE id = ?", (restaurant_id.strip(),)
        ).fetchone()
    if not row:
        raise NotFoundError(f"Restaurant '{restaurant_id}' not found.", code="restaurant_not_found")
    return _row_to_restaurant(row)


def get_restaurant_menu(
    db_path: Path | str,
    restaurant_id: str,
    *,
    veg_type: str | None = None,
    jain_friendly: bool | None = None,
    exclude_allergens: list[str] | None = None,
    max_price: int | None = None,
) -> dict[str, Any]:
    restaurant = get_restaurant(db_path, restaurant_id)
    dish_result = search_dishes(
        db_path,
        restaurant_id=restaurant["id"],
        veg_type=veg_type,
        jain_friendly=jain_friendly,
        exclude_allergens=exclude_allergens,
        max_price=max_price,
        limit=200,
        offset=0,
    )
    return {
        "restaurant": restaurant,
        "items": dish_result["items"],
        "total": dish_result["total"],
    }


def get_dish(db_path: Path | str, dish_id: str) -> dict[str, Any]:
    with connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT d.*, r.name AS restaurant_name, r.city AS restaurant_city, r.is_open AS restaurant_is_open
            FROM dishes d
            JOIN restaurants r ON r.id = d.restaurant_id
            WHERE d.id = ?
            """,
            (dish_id.strip(),),
        ).fetchone()
        if not row:
            raise NotFoundError(f"Dish '{dish_id}' not found.", code="dish_not_found")
        allergens_map = _fetch_allergens_map(conn, [row["id"]])
    return _row_to_dish(row, allergens_map)


def search_dishes(
    db_path: Path | str,
    *,
    q: str | None = None,
    ingredient: str | None = None,
    restaurant_id: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    veg_type: str | None = None,
    jain_friendly: bool | None = None,
    exclude_allergens: list[str] | None = None,
    min_price: int | None = None,
    max_price: int | None = None,
    spice_min: int | None = None,
    spice_max: int | None = None,
    max_prep_minutes: int | None = None,
    open_only: bool = False,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    base_clauses: list[str] = []
    base_params: list[Any] = []

    if restaurant_id:
        base_clauses.append("d.restaurant_id = ?")
        base_params.append(restaurant_id.strip())
    if city:
        base_clauses.append("LOWER(r.city) = LOWER(?)")
        base_params.append(city.strip())
    if cuisine:
        base_clauses.append("LOWER(r.cuisine) LIKE LOWER(?)")
        base_params.append(f"%{cuisine.strip()}%")
    if open_only:
        base_clauses.append("r.is_open = 1")
    if veg_type:
        base_clauses.append("d.veg_type = ?")
        base_params.append(veg_type.strip().lower())
    if jain_friendly is not None:
        base_clauses.append("d.jain_friendly = ?")
        base_params.append(int(jain_friendly))
    if min_price is not None:
        base_clauses.append("d.price >= ?")
        base_params.append(min_price)
    if max_price is not None:
        base_clauses.append("d.price <= ?")
        base_params.append(max_price)
    if spice_min is not None:
        base_clauses.append("d.spice_level >= ?")
        base_params.append(spice_min)
    if spice_max is not None:
        base_clauses.append("d.spice_level <= ?")
        base_params.append(spice_max)
    if max_prep_minutes is not None:
        base_clauses.append("d.prep_minutes <= ?")
        base_params.append(max_prep_minutes)
    if q:
        like = f"%{q.strip()}%"
        base_clauses.append("(LOWER(d.name) LIKE LOWER(?) OR LOWER(r.name) LIKE LOWER(?) OR LOWER(r.cuisine) LIKE LOWER(?))")
        base_params.extend([like, like, like])
    if ingredient:
        # Dataset has no separate ingredients column; match conservatively against dish name only.
        base_clauses.append("LOWER(d.name) LIKE LOWER(?)")
        base_params.append(f"%{ingredient.strip()}%")

    cleaned_excludes = sorted(
        {a.strip().lower() for a in (exclude_allergens or []) if a and a.strip()}
    )

    allergen_clauses = list(base_clauses)
    allergen_params = list(base_params)
    if cleaned_excludes:
        # Conservative allergen rule:
        # 1. Exclude dishes whose allergen info is unknown (allergen_info_known = 0).
        # 2. Exclude dishes declaring any excluded allergen.
        allergen_clauses.append("d.allergen_info_known = 1")
        placeholders = ",".join("?" for _ in cleaned_excludes)
        allergen_clauses.append(
            f"""
            NOT EXISTS (
                SELECT 1 FROM dish_allergens da
                WHERE da.dish_id = d.id AND da.allergen_code IN ({placeholders})
            )
            """
        )
        allergen_params.extend(cleaned_excludes)

    where_sql = f"WHERE {' AND '.join(allergen_clauses)}" if allergen_clauses else ""

    with connect(db_path) as conn:
        excluded_unknown = 0
        if cleaned_excludes:
            unknown_clauses = [*base_clauses, "d.allergen_info_known = 0"]
            unknown_sql = f"WHERE {' AND '.join(unknown_clauses)}"
            excluded_unknown = conn.execute(
                f"""
                SELECT COUNT(*) FROM dishes d
                JOIN restaurants r ON r.id = d.restaurant_id
                {unknown_sql}
                """,
                base_params,
            ).fetchone()[0]

        total = conn.execute(
            f"""
            SELECT COUNT(*) FROM dishes d
            JOIN restaurants r ON r.id = d.restaurant_id
            {where_sql}
            """,
            allergen_params,
        ).fetchone()[0]

        rows = conn.execute(
            f"""
            SELECT d.*, r.name AS restaurant_name, r.city AS restaurant_city, r.is_open AS restaurant_is_open
            FROM dishes d
            JOIN restaurants r ON r.id = d.restaurant_id
            {where_sql}
            ORDER BY d.rating DESC, d.price ASC, d.id ASC
            LIMIT ? OFFSET ?
            """,
            [*allergen_params, limit, offset],
        ).fetchall()

        allergens_map = _fetch_allergens_map(conn, [r["id"] for r in rows])

    return {
        "items": [_row_to_dish(r, allergens_map) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
        "excluded_unknown_allergen_count": excluded_unknown,
        "ingredients_data_available": False,
    }
