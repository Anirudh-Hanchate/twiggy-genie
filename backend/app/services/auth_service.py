"""Shared authentication, user profile, address, and personal token services."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.core.errors import ConflictError, NotFoundError, UnauthorizedError, ValidationError
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_personal_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.db.connection import connect, transaction


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _normalize_allergens(allergens: list[str] | None) -> list[str]:
    if not allergens:
        return []
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in allergens:
        code = item.strip().lower()
        if code and code not in seen:
            seen.add(code)
            cleaned.append(code)
    return cleaned


def _row_to_user(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "email": row["email"],
        "name": row["name"],
        "city": row["city"],
        "diet": row["diet"],
        "allergens": json.loads(row["allergens_json"] or "[]"),
        "budget": row["budget"],
        "created_at": row["created_at"],
    }


def _row_to_address(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "label": row["label"],
        "address_text": row["address_text"],
        "city": row["city"],
        "lat": row["lat"],
        "lng": row["lng"],
        "is_default": bool(row["is_default"]),
        "created_at": row["created_at"],
    }


def register_user(
    db_path: Path | str,
    settings: Settings,
    *,
    email: str,
    password: str,
    name: str,
    city: str | None = None,
    diet: str | None = None,
    allergens: list[str] | None = None,
    budget: int | None = None,
) -> dict[str, Any]:
    normalized_email = email.strip().lower()
    if "@" not in normalized_email or "." not in normalized_email.split("@")[-1]:
        raise ValidationError("Please provide a valid email address.")

    user_id = f"U-{uuid.uuid4().hex[:12]}"
    pw_hash = hash_password(password)
    allergens_list = _normalize_allergens(allergens)

    with connect(db_path) as conn:
        existing = conn.execute(
            "SELECT id FROM users WHERE email = ?", (normalized_email,)
        ).fetchone()
        if existing:
            raise ConflictError("An account with this email already exists.", code="email_exists")

        with transaction(conn):
            conn.execute(
                """
                INSERT INTO users (id, email, password_hash, name, city, diet, allergens_json, budget)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    normalized_email,
                    pw_hash,
                    name.strip(),
                    city.strip() if city else None,
                    diet,
                    json.dumps(allergens_list),
                    budget,
                ),
            )
            # Provision an empty cart for the new user right away.
            conn.execute(
                "INSERT INTO carts (id, user_id) VALUES (?, ?)",
                (f"C-{uuid.uuid4().hex[:12]}", user_id),
            )

        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    token = create_access_token(user_id, settings.secret_key, settings.token_ttl_hours)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _row_to_user(row),
    }


def login_user(
    db_path: Path | str,
    settings: Settings,
    *,
    email: str,
    password: str,
) -> dict[str, Any]:
    normalized_email = email.strip().lower()
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE email = ?", (normalized_email,)
        ).fetchone()

    if not row or not verify_password(password, row["password_hash"]):
        raise UnauthorizedError("Invalid email or password.", code="invalid_credentials")

    token = create_access_token(row["id"], settings.secret_key, settings.token_ttl_hours)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _row_to_user(row),
    }


def authenticate_bearer_token(
    db_path: Path | str,
    settings: Settings,
    token: str,
) -> dict[str, Any]:
    """Resolve authenticated user from either a signed HS256 token or a revocable personal token."""
    raw = token.strip()
    if not raw:
        raise UnauthorizedError("Missing authentication token.")

    user_id: str | None = None
    with connect(db_path) as conn:
        if raw.startswith("twg_"):
            tok_hash = hash_token(raw)
            tok_row = conn.execute(
                "SELECT user_id, expires_at, revoked_at FROM auth_tokens WHERE token_hash = ?",
                (tok_hash,),
            ).fetchone()
            if not tok_row or tok_row["revoked_at"] is not None:
                raise UnauthorizedError("Invalid or revoked personal access token.")
            if tok_row["expires_at"]:
                exp = datetime.strptime(tok_row["expires_at"], "%Y-%m-%dT%H:%M:%SZ").replace(
                    tzinfo=timezone.utc
                )
                if exp < _utc_now():
                    raise UnauthorizedError("Personal access token has expired.")
            user_id = tok_row["user_id"]
        else:
            user_id = decode_access_token(raw, settings.secret_key)
            if not user_id:
                raise UnauthorizedError("Invalid or expired access token.")

        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user_row:
            raise UnauthorizedError("Authenticated user no longer exists.")

    return _row_to_user(user_row)


def get_user_profile(db_path: Path | str, user_id: str) -> dict[str, Any]:
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise NotFoundError("User not found.")
    return _row_to_user(row)


def update_user_profile(
    db_path: Path | str,
    user_id: str,
    *,
    name: str | None = None,
    city: str | None = None,
    diet: str | None = None,
    allergens: list[str] | None = None,
    budget: int | None = None,
    fields_set: set[str] | None = None,
) -> dict[str, Any]:
    active_fields = fields_set if fields_set is not None else {
        k for k, v in {
            "name": name,
            "city": city,
            "diet": diet,
            "allergens": allergens,
            "budget": budget,
        }.items()
        if v is not None
    }

    updates: list[str] = []
    params: list[Any] = []
    if "name" in active_fields and name is not None:
        updates.append("name = ?")
        params.append(name.strip())
    if "city" in active_fields:
        updates.append("city = ?")
        params.append(city.strip() if city else None)
    if "diet" in active_fields:
        updates.append("diet = ?")
        params.append(diet)
    if "allergens" in active_fields and allergens is not None:
        updates.append("allergens_json = ?")
        params.append(json.dumps(_normalize_allergens(allergens)))
    if "budget" in active_fields:
        updates.append("budget = ?")
        params.append(budget)

    with connect(db_path) as conn:
        if updates:
            updates.append("updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')")
            params.append(user_id)
            with transaction(conn):
                conn.execute(
                    f"UPDATE users SET {', '.join(updates)} WHERE id = ?",
                    params,
                )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise NotFoundError("User not found.")
    return _row_to_user(row)


def create_personal_token(
    db_path: Path | str,
    user_id: str,
    *,
    label: str,
    expires_in_days: int | None = 30,
) -> dict[str, Any]:
    token_id = f"TOK-{uuid.uuid4().hex[:10]}"
    raw_token, token_hash = generate_personal_token()
    now = _utc_now()
    expires_at = _fmt(now + timedelta(days=expires_in_days)) if expires_in_days else None

    with connect(db_path) as conn:
        with transaction(conn):
            conn.execute(
                """
                INSERT INTO auth_tokens (id, user_id, token_hash, label, expires_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (token_id, user_id, token_hash, label.strip(), expires_at),
            )
        row = conn.execute("SELECT * FROM auth_tokens WHERE id = ?", (token_id,)).fetchone()

    return {
        "id": row["id"],
        "label": row["label"],
        "token": raw_token,
        "expires_at": row["expires_at"],
        "created_at": row["created_at"],
    }


def list_personal_tokens(db_path: Path | str, user_id: str) -> list[dict[str, Any]]:
    with connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, label, expires_at, revoked_at, created_at
            FROM auth_tokens
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def revoke_personal_token(db_path: Path | str, user_id: str, token_id: str) -> None:
    with connect(db_path) as conn:
        with transaction(conn):
            cur = conn.execute(
                """
                UPDATE auth_tokens
                SET revoked_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
                WHERE id = ? AND user_id = ? AND revoked_at IS NULL
                """,
                (token_id, user_id),
            )
            if cur.rowcount == 0:
                raise NotFoundError("Token not found or already revoked.")


def list_addresses(db_path: Path | str, user_id: str) -> list[dict[str, Any]]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM addresses WHERE user_id = ? ORDER BY is_default DESC, created_at DESC",
            (user_id,),
        ).fetchall()
    return [_row_to_address(row) for row in rows]


def create_address(
    db_path: Path | str,
    user_id: str,
    *,
    label: str,
    address_text: str,
    city: str,
    lat: float | None = None,
    lng: float | None = None,
    is_default: bool = False,
) -> dict[str, Any]:
    address_id = f"ADDR-{uuid.uuid4().hex[:10]}"
    with connect(db_path) as conn:
        with transaction(conn):
            if is_default:
                conn.execute("UPDATE addresses SET is_default = 0 WHERE user_id = ?", (user_id,))
            conn.execute(
                """
                INSERT INTO addresses (id, user_id, label, address_text, city, lat, lng, is_default)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    address_id,
                    user_id,
                    label.strip(),
                    address_text.strip(),
                    city.strip(),
                    lat,
                    lng,
                    int(is_default),
                ),
            )
        row = conn.execute("SELECT * FROM addresses WHERE id = ?", (address_id,)).fetchone()
    return _row_to_address(row)


def delete_address(db_path: Path | str, user_id: str, address_id: str) -> None:
    with connect(db_path) as conn:
        with transaction(conn):
            cur = conn.execute(
                "DELETE FROM addresses WHERE id = ? AND user_id = ?",
                (address_id, user_id),
            )
            if cur.rowcount == 0:
                raise NotFoundError("Address not found.")
