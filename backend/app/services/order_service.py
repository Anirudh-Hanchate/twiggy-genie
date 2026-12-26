"""Shared checkout validation, order creation, history, and status simulation services."""

from __future__ import annotations

import json
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.db.connection import connect, transaction
from app.services.cart_service import _build_cart_response, _ensure_cart
from app.services.eta_service import estimate_delivery_eta

ALLOWED_TRANSITIONS: dict[str, list[str]] = {
    "confirmed": ["preparing", "cancelled"],
    "preparing": ["out_for_delivery"],
    "out_for_delivery": ["delivered"],
    "delivered": [],
    "cancelled": [],
}

NEXT_SIMULATED_STATUS: dict[str, str] = {
    "confirmed": "preparing",
    "preparing": "out_for_delivery",
    "out_for_delivery": "delivered",
}

CONFIRMATION_TTL_MINUTES = 15


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_utc(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _build_allergen_warnings(
    user_allergens: list[str],
    cart: dict[str, Any],
) -> list[str]:
    warnings: list[str] = []
    user_set = {a.strip().lower() for a in user_allergens if a and a.strip()}
    for item in cart["items"]:
        if not item["allergen_info_known"]:
            warnings.append(
                f"UNKNOWN ALLERGENS: '{item['dish_name']}' ({item['dish_id']}) has missing allergen data and cannot be guaranteed safe."
            )
            continue
        conflicts = sorted(user_set.intersection(a.lower() for a in (item["allergens"] or [])))
        if conflicts:
            warnings.append(
                f"ALLERGEN ALERT: '{item['dish_name']}' ({item['dish_id']}) contains {', '.join(conflicts)} from your profile."
            )
    return warnings


def _load_order(conn: sqlite3.Connection, order_row: sqlite3.Row) -> dict[str, Any]:
    rest = conn.execute(
        "SELECT name FROM restaurants WHERE id = ?", (order_row["restaurant_id"],)
    ).fetchone()
    item_rows = conn.execute(
        "SELECT * FROM order_items WHERE order_id = ? ORDER BY id ASC",
        (order_row["id"],),
    ).fetchall()
    items = []
    for item in item_rows:
        known = bool(item["allergen_info_known_snapshot"])
        allergens = json.loads(item["allergens_snapshot_json"]) if (known and item["allergens_snapshot_json"] is not None) else None
        items.append(
            {
                "dish_id": item["dish_id"],
                "dish_name": item["dish_name_snapshot"],
                "unit_price": item["unit_price_snapshot"],
                "quantity": item["quantity"],
                "line_total": item["unit_price_snapshot"] * item["quantity"],
                "allergen_info_known": known,
                "allergens": allergens,
            }
        )

    status = order_row["status"]
    return {
        "id": order_row["id"],
        "restaurant_id": order_row["restaurant_id"],
        "restaurant_name": rest["name"] if rest else None,
        "status": status,
        "allowed_next_statuses": ALLOWED_TRANSITIONS.get(status, []),
        "delivery_address_text": order_row["delivery_address_text"],
        "delivery_lat": order_row["delivery_lat"],
        "delivery_lng": order_row["delivery_lng"],
        "subtotal": order_row["subtotal"],
        "delivery_fee": order_row["delivery_fee"],
        "tax": order_row["tax"],
        "total_amount": order_row["total_amount"],
        "eta_minutes": order_row["eta_minutes"],
        "eta_basis": order_row["eta_basis"],
        "items": items,
        "created_at": order_row["created_at"],
        "status_updated_at": order_row["status_updated_at"],
    }


def prepare_order(
    db_path: Path | str,
    settings: Settings,
    user_id: str,
    *,
    address_id: str | None = None,
) -> dict[str, Any]:
    """Validate cart and issue a short-lived server confirmation token WITHOUT placing an order."""
    with connect(db_path) as conn:
        user_row = conn.execute(
            "SELECT allergens_json FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if not user_row:
            raise NotFoundError("User not found.")
        user_allergens = json.loads(user_row["allergens_json"] or "[]")

        with transaction(conn):
            cart_row = _ensure_cart(conn, user_id)
            cart = _build_cart_response(conn, cart_row, settings)

        if not cart["items"] or not cart["restaurant_id"]:
            raise ValidationError("Your cart is empty.", code="empty_cart")

        rest = conn.execute(
            "SELECT * FROM restaurants WHERE id = ?", (cart["restaurant_id"],)
        ).fetchone()
        if not rest or not bool(rest["is_open"]):
            raise ConflictError(
                f"Restaurant '{cart['restaurant_name']}' is currently closed and cannot accept orders.",
                code="restaurant_closed",
            )

        address_row = None
        if address_id:
            address_row = conn.execute(
                "SELECT * FROM addresses WHERE id = ? AND user_id = ?",
                (address_id.strip(), user_id),
            ).fetchone()
            if not address_row:
                raise NotFoundError("Delivery address not found.", code="address_not_found")
        else:
            address_row = conn.execute(
                "SELECT * FROM addresses WHERE user_id = ? ORDER BY is_default DESC, created_at DESC LIMIT 1",
                (user_id,),
            ).fetchone()

        prep_values = [item["prep_minutes"] for item in cart["items"] if item["prep_minutes"] is not None]
        max_prep = max(prep_values) if prep_values else None
        eta_minutes, eta_basis = estimate_delivery_eta(
            prep_minutes=max_prep,
            rest_lat=rest["lat"],
            rest_lng=rest["lng"],
            user_lat=address_row["lat"] if address_row else None,
            user_lng=address_row["lng"] if address_row else None,
            avg_speed_kmh=settings.avg_delivery_speed_kmh,
            pickup_buffer_minutes=settings.pickup_buffer_minutes,
        )

        allergen_warnings = _build_allergen_warnings(user_allergens, cart)
        total_amount = cart["charges"]["total_amount"]
        requires_high_value = total_amount > settings.high_value_order_threshold

        token = f"cnf_{secrets.token_urlsafe(24)}"
        expires_at = _fmt(_utc_now() + timedelta(minutes=CONFIRMATION_TTL_MINUTES))
        snapshot = {
            "restaurant_id": cart["restaurant_id"],
            "items": [
                {"dish_id": i["dish_id"], "quantity": i["quantity"], "unit_price": i["unit_price"]}
                for i in cart["items"]
            ],
            "charges": cart["charges"],
            "eta_minutes": eta_minutes,
            "eta_basis": eta_basis,
        }

        with transaction(conn):
            conn.execute(
                """
                INSERT INTO order_confirmations (
                    token, user_id, address_id, cart_snapshot_json,
                    total_amount, requires_high_value_confirm, expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    token,
                    user_id,
                    address_row["id"] if address_row else None,
                    json.dumps(snapshot),
                    total_amount,
                    int(requires_high_value),
                    expires_at,
                ),
            )

    return {
        "confirmation_token": token,
        "expires_at": expires_at,
        "restaurant_id": cart["restaurant_id"],
        "restaurant_name": cart["restaurant_name"],
        "item_count": cart["item_count"],
        "items": cart["items"],
        "charges": cart["charges"],
        "delivery_address_text": address_row["address_text"] if address_row else None,
        "eta_minutes": eta_minutes,
        "eta_basis": eta_basis,
        "allergen_warnings": allergen_warnings,
        "requires_high_value_confirm": requires_high_value,
        "high_value_threshold": settings.high_value_order_threshold,
    }


def place_order(
    db_path: Path | str,
    settings: Settings,
    user_id: str,
    *,
    confirmation_token: str,
    confirmed: bool,
    high_value_confirmed: bool = False,
) -> dict[str, Any]:
    """Create an order only after explicit confirmation against a valid server-issued token."""
    if not confirmed:
        raise ValidationError(
            "Explicit user confirmation (confirmed=true) is required before placing an order.",
            code="confirmation_required",
        )

    with connect(db_path) as conn:
        conf = conn.execute(
            "SELECT * FROM order_confirmations WHERE token = ? AND user_id = ?",
            (confirmation_token.strip(), user_id),
        ).fetchone()
        if not conf:
            raise NotFoundError(
                "Invalid confirmation token for this user.",
                code="invalid_confirmation_token",
            )
        if conf["used_at"] is not None:
            raise ConflictError("Confirmation token has already been used.", code="token_used")
        if _parse_utc(conf["expires_at"]) < _utc_now():
            raise ConflictError("Confirmation token has expired. Please review your cart again.", code="token_expired")

        if bool(conf["requires_high_value_confirm"]) and not high_value_confirmed:
            raise ConflictError(
                f"Order total (INR {conf['total_amount']}) exceeds INR {settings.high_value_order_threshold}. Explicit high-value confirmation (high_value_confirmed=true) is required.",
                code="high_value_confirmation_required",
                details={
                    "total_amount": conf["total_amount"],
                    "threshold": settings.high_value_order_threshold,
                },
            )

        snapshot = json.loads(conf["cart_snapshot_json"])

        with transaction(conn):
            cart_row = _ensure_cart(conn, user_id)
            cart = _build_cart_response(conn, cart_row, settings)
            if not cart["items"] or not cart["restaurant_id"]:
                raise ValidationError("Your cart is empty.", code="empty_cart")

            # Verify restaurant is still open at order placement time.
            rest = conn.execute(
                "SELECT id, is_open FROM restaurants WHERE id = ?", (cart["restaurant_id"],)
            ).fetchone()
            if not rest or not bool(rest["is_open"]):
                raise ConflictError(
                    "Restaurant is currently closed and cannot accept orders.",
                    code="restaurant_closed",
                )

            # Verify authoritative cart contents & total match what the user confirmed.
            current_items_sig = [
                {"dish_id": i["dish_id"], "quantity": i["quantity"], "unit_price": i["unit_price"]}
                for i in cart["items"]
            ]
            if (
                cart["restaurant_id"] != snapshot["restaurant_id"]
                or current_items_sig != snapshot["items"]
                or cart["charges"]["total_amount"] != conf["total_amount"]
            ):
                raise ConflictError(
                    "Your cart or menu prices changed since checkout preview. Please prepare and confirm your order again.",
                    code="cart_changed",
                )

            address_row = None
            if conf["address_id"]:
                address_row = conn.execute(
                    "SELECT * FROM addresses WHERE id = ? AND user_id = ?",
                    (conf["address_id"], user_id),
                ).fetchone()

            order_id = f"ORD-{uuid.uuid4().hex[:10].upper()}"
            charges = cart["charges"]
            conn.execute(
                """
                INSERT INTO orders (
                    id, user_id, restaurant_id, delivery_address_text, delivery_lat, delivery_lng,
                    status, subtotal, delivery_fee, tax, total_amount, eta_minutes, eta_basis
                ) VALUES (?, ?, ?, ?, ?, ?, 'confirmed', ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    user_id,
                    cart["restaurant_id"],
                    address_row["address_text"] if address_row else None,
                    address_row["lat"] if address_row else None,
                    address_row["lng"] if address_row else None,
                    charges["subtotal"],
                    charges["delivery_fee"],
                    charges["tax"],
                    charges["total_amount"],
                    snapshot["eta_minutes"],
                    snapshot["eta_basis"],
                ),
            )

            conn.executemany(
                """
                INSERT INTO order_items (
                    order_id, dish_id, dish_name_snapshot, unit_price_snapshot,
                    quantity, allergen_info_known_snapshot, allergens_snapshot_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        order_id,
                        item["dish_id"],
                        item["dish_name"],
                        item["unit_price"],
                        item["quantity"],
                        int(item["allergen_info_known"]),
                        json.dumps(item["allergens"]) if item["allergen_info_known"] else None,
                    )
                    for item in cart["items"]
                ],
            )

            # Consume confirmation token and clear cart atomically.
            conn.execute(
                "UPDATE order_confirmations SET used_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE token = ?",
                (confirmation_token.strip(),),
            )
            conn.execute("DELETE FROM cart_items WHERE cart_id = ?", (cart_row["id"],))
            conn.execute(
                "UPDATE carts SET restaurant_id = NULL, updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?",
                (cart_row["id"],),
            )

            order_row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
            return _load_order(conn, order_row)


def list_orders(db_path: Path | str, user_id: str) -> dict[str, Any]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC, rowid DESC",
            (user_id,),
        ).fetchall()
        items = [_load_order(conn, row) for row in rows]
    return {"items": items, "total": len(items)}


def get_order(db_path: Path | str, user_id: str, order_id: str) -> dict[str, Any]:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM orders WHERE id = ? AND user_id = ?",
            (order_id.strip(), user_id),
        ).fetchone()
        if not row:
            raise NotFoundError(f"Order '{order_id}' not found.", code="order_not_found")
        return _load_order(conn, row)


def advance_order_status(db_path: Path | str, user_id: str, order_id: str) -> dict[str, Any]:
    """Advance an order to the next realistic fulfillment state."""
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM orders WHERE id = ? AND user_id = ?",
            (order_id.strip(), user_id),
        ).fetchone()
        if not row:
            raise NotFoundError(f"Order '{order_id}' not found.", code="order_not_found")

        current_status = row["status"]
        next_status = NEXT_SIMULATED_STATUS.get(current_status)
        if not next_status:
            raise ConflictError(
                f"Order in status '{current_status}' cannot be advanced further.",
                code="invalid_status_transition",
            )

        with transaction(conn):
            conn.execute(
                """
                UPDATE orders
                SET status = ?, status_updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
                WHERE id = ? AND user_id = ?
                """,
                (next_status, row["id"], user_id),
            )
            updated = conn.execute("SELECT * FROM orders WHERE id = ?", (row["id"],)).fetchone()
            return _load_order(conn, updated)


def cancel_order(db_path: Path | str, user_id: str, order_id: str) -> dict[str, Any]:
    """Cancel an order only if preparation has not started yet."""
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM orders WHERE id = ? AND user_id = ?",
            (order_id.strip(), user_id),
        ).fetchone()
        if not row:
            raise NotFoundError(f"Order '{order_id}' not found.", code="order_not_found")

        current_status = row["status"]
        if "cancelled" not in ALLOWED_TRANSITIONS.get(current_status, []):
            raise ConflictError(
                f"Order in status '{current_status}' can no longer be cancelled.",
                code="invalid_status_transition",
            )

        with transaction(conn):
            conn.execute(
                """
                UPDATE orders
                SET status = 'cancelled', status_updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
                WHERE id = ? AND user_id = ?
                """,
                (row["id"], user_id),
            )
            updated = conn.execute("SELECT * FROM orders WHERE id = ?", (row["id"],)).fetchone()
            return _load_order(conn, updated)
