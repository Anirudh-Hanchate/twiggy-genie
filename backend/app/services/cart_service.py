"""Shared shopping cart services with strict per-user isolation and authoritative DB pricing."""

from __future__ import annotations

import math
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.db.connection import connect, transaction
from app.services.catalog_service import _fetch_allergens_map


def calculate_charges(subtotal: int, settings: Settings) -> dict[str, Any]:
    """Compute delivery fee, tax, and authoritative total from subtotal."""
    if subtotal <= 0:
        return {
            "subtotal": 0,
            "delivery_fee": 0,
            "tax": 0,
            "total_amount": 0,
            "free_delivery_threshold": settings.free_delivery_threshold,
            "tax_rate": settings.tax_rate,
        }
    delivery_fee = 0 if subtotal >= settings.free_delivery_threshold else settings.delivery_fee_rupees
    tax = math.floor(subtotal * settings.tax_rate + 0.5)
    return {
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "tax": tax,
        "total_amount": subtotal + delivery_fee + tax,
        "free_delivery_threshold": settings.free_delivery_threshold,
        "tax_rate": settings.tax_rate,
    }


def _ensure_cart(conn: sqlite3.Connection, user_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM carts WHERE user_id = ?", (user_id,)).fetchone()
    if row:
        return row
    cart_id = f"C-{uuid.uuid4().hex[:12]}"
    conn.execute("INSERT INTO carts (id, user_id) VALUES (?, ?)", (cart_id, user_id))
    return conn.execute("SELECT * FROM carts WHERE user_id = ?", (user_id,)).fetchone()


def _build_cart_response(
    conn: sqlite3.Connection, cart_row: sqlite3.Row, settings: Settings
) -> dict[str, Any]:
    item_rows = conn.execute(
        """
        SELECT ci.dish_id, ci.quantity,
               d.name AS dish_name, d.veg_type, d.jain_friendly, d.spice_level,
               d.price AS unit_price, d.prep_minutes, d.allergen_info_known
        FROM cart_items ci
        JOIN dishes d ON d.id = ci.dish_id
        WHERE ci.cart_id = ?
        ORDER BY ci.id ASC
        """,
        (cart_row["id"],),
    ).fetchall()

    allergens_map = _fetch_allergens_map(conn, [r["dish_id"] for r in item_rows])

    items: list[dict[str, Any]] = []
    subtotal = 0
    item_count = 0
    allergens_present: set[str] = set()
    has_unknown_allergens = False

    for row in item_rows:
        known = bool(row["allergen_info_known"])
        dish_allergens = allergens_map.get(row["dish_id"], []) if known else None
        if not known:
            has_unknown_allergens = True
        else:
            allergens_present.update(dish_allergens or [])

        line_total = row["unit_price"] * row["quantity"]
        subtotal += line_total
        item_count += row["quantity"]
        items.append(
            {
                "dish_id": row["dish_id"],
                "dish_name": row["dish_name"],
                "veg_type": row["veg_type"],
                "jain_friendly": bool(row["jain_friendly"]),
                "spice_level": row["spice_level"],
                "unit_price": row["unit_price"],
                "quantity": row["quantity"],
                "line_total": line_total,
                "prep_minutes": row["prep_minutes"],
                "allergen_info_known": known,
                "allergens": dish_allergens,
            }
        )

    rest_row = None
    if cart_row["restaurant_id"]:
        rest_row = conn.execute(
            "SELECT id, name, is_open FROM restaurants WHERE id = ?",
            (cart_row["restaurant_id"],),
        ).fetchone()

    return {
        "cart_id": cart_row["id"],
        "restaurant_id": rest_row["id"] if rest_row else None,
        "restaurant_name": rest_row["name"] if rest_row else None,
        "restaurant_is_open": bool(rest_row["is_open"]) if rest_row else None,
        "items": items,
        "item_count": item_count,
        "charges": calculate_charges(subtotal, settings),
        "allergens_present": sorted(allergens_present),
        "has_unknown_allergens": has_unknown_allergens,
        "updated_at": cart_row["updated_at"],
    }


def get_cart(db_path: Path | str, settings: Settings, user_id: str) -> dict[str, Any]:
    with connect(db_path) as conn:
        with transaction(conn):
            cart_row = _ensure_cart(conn, user_id)
        return _build_cart_response(conn, cart_row, settings)


def add_to_cart(
    db_path: Path | str,
    settings: Settings,
    user_id: str,
    *,
    dish_id: str,
    quantity: int = 1,
    replace_cart: bool = False,
) -> dict[str, Any]:
    if quantity < 1:
        raise ValidationError("Quantity must be at least 1.")

    with connect(db_path) as conn:
        dish = conn.execute(
            """
            SELECT d.id, d.restaurant_id, d.name, r.name AS restaurant_name, r.is_open
            FROM dishes d
            JOIN restaurants r ON r.id = d.restaurant_id
            WHERE d.id = ?
            """,
            (dish_id.strip(),),
        ).fetchone()
        if not dish:
            raise NotFoundError(f"Dish '{dish_id}' not found.", code="dish_not_found")
        if not bool(dish["is_open"]):
            raise ConflictError(
                f"Restaurant '{dish['restaurant_name']}' ({dish['restaurant_id']}) is currently closed and cannot accept orders.",
                code="restaurant_closed",
            )

        with transaction(conn):
            cart_row = _ensure_cart(conn, user_id)
            if cart_row["restaurant_id"] and cart_row["restaurant_id"] != dish["restaurant_id"]:
                if not replace_cart:
                    raise ConflictError(
                        "Your cart already contains items from another restaurant. Clear the cart or set replace_cart=true.",
                        code="different_restaurant",
                        details={
                            "current_restaurant_id": cart_row["restaurant_id"],
                            "requested_restaurant_id": dish["restaurant_id"],
                        },
                    )
                conn.execute("DELETE FROM cart_items WHERE cart_id = ?", (cart_row["id"],))

            conn.execute(
                """
                UPDATE carts
                SET restaurant_id = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
                WHERE id = ?
                """,
                (dish["restaurant_id"], cart_row["id"]),
            )
            conn.execute(
                """
                INSERT INTO cart_items (cart_id, dish_id, quantity)
                VALUES (?, ?, ?)
                ON CONFLICT(cart_id, dish_id) DO UPDATE SET
                    quantity = cart_items.quantity + excluded.quantity
                """,
                (cart_row["id"], dish["id"], quantity),
            )
            cart_row = conn.execute("SELECT * FROM carts WHERE id = ?", (cart_row["id"],)).fetchone()

        return _build_cart_response(conn, cart_row, settings)


def update_cart_item(
    db_path: Path | str,
    settings: Settings,
    user_id: str,
    *,
    dish_id: str,
    quantity: int,
) -> dict[str, Any]:
    if quantity < 1:
        raise ValidationError("Quantity must be at least 1. Use remove endpoint to delete an item.")

    with connect(db_path) as conn:
        with transaction(conn):
            cart_row = _ensure_cart(conn, user_id)
            cur = conn.execute(
                "UPDATE cart_items SET quantity = ? WHERE cart_id = ? AND dish_id = ?",
                (quantity, cart_row["id"], dish_id.strip()),
            )
            if cur.rowcount == 0:
                raise NotFoundError(f"Dish '{dish_id}' is not in your cart.", code="cart_item_not_found")
            conn.execute(
                "UPDATE carts SET updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?",
                (cart_row["id"],),
            )
            cart_row = conn.execute("SELECT * FROM carts WHERE id = ?", (cart_row["id"],)).fetchone()
        return _build_cart_response(conn, cart_row, settings)


def remove_from_cart(
    db_path: Path | str,
    settings: Settings,
    user_id: str,
    *,
    dish_id: str,
) -> dict[str, Any]:
    with connect(db_path) as conn:
        with transaction(conn):
            cart_row = _ensure_cart(conn, user_id)
            cur = conn.execute(
                "DELETE FROM cart_items WHERE cart_id = ? AND dish_id = ?",
                (cart_row["id"], dish_id.strip()),
            )
            if cur.rowcount == 0:
                raise NotFoundError(f"Dish '{dish_id}' is not in your cart.", code="cart_item_not_found")

            remaining = conn.execute(
                "SELECT COUNT(*) FROM cart_items WHERE cart_id = ?", (cart_row["id"],)
            ).fetchone()[0]
            if remaining == 0:
                conn.execute(
                    "UPDATE carts SET restaurant_id = NULL, updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?",
                    (cart_row["id"],),
                )
            else:
                conn.execute(
                    "UPDATE carts SET updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?",
                    (cart_row["id"],),
                )
            cart_row = conn.execute("SELECT * FROM carts WHERE id = ?", (cart_row["id"],)).fetchone()
        return _build_cart_response(conn, cart_row, settings)


def clear_cart(db_path: Path | str, settings: Settings, user_id: str) -> dict[str, Any]:
    with connect(db_path) as conn:
        with transaction(conn):
            cart_row = _ensure_cart(conn, user_id)
            conn.execute("DELETE FROM cart_items WHERE cart_id = ?", (cart_row["id"],))
            conn.execute(
                "UPDATE carts SET restaurant_id = NULL, updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?",
                (cart_row["id"],),
            )
            cart_row = conn.execute("SELECT * FROM carts WHERE id = ?", (cart_row["id"],)).fetchone()
        return _build_cart_response(conn, cart_row, settings)
