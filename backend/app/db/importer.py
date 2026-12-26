"""Validated, idempotent dataset importer for Twiggy Genie SQLite database."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.db.connection import connect, transaction
from app.db.migrator import run_migrations

logger = logging.getLogger(__name__)

VALID_VEG_TYPES = frozenset({"veg", "egg", "nonveg"})
ALLERGEN_DISPLAY_NAMES = {
    "dairy": "Dairy",
    "egg": "Egg",
    "gluten": "Gluten",
    "peanut": "Peanut",
    "shellfish": "Shellfish",
    "soy": "Soy",
    "tree_nut": "Tree Nut",
}


@dataclass
class ImportReport:
    db_path: str
    source_dir: str
    mode: str
    migrations_applied: list[str] = field(default_factory=list)
    restaurants_imported: int = 0
    restaurants_closed: int = 0
    dishes_imported: int = 0
    dishes_with_unknown_allergens: int = 0
    dishes_with_no_declared_allergens: int = 0
    allergens_imported: int = 0
    dish_allergen_links: int = 0
    intents_found: int = 0
    records_skipped: int = 0
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    status: str = "success"

    def to_dict(self) -> dict[str, Any]:
        return {
            "db_path": self.db_path,
            "source_dir": self.source_dir,
            "mode": self.mode,
            "migrations_applied": self.migrations_applied,
            "restaurants_imported": self.restaurants_imported,
            "restaurants_closed": self.restaurants_closed,
            "dishes_imported": self.dishes_imported,
            "dishes_with_unknown_allergens": self.dishes_with_unknown_allergens,
            "dishes_with_no_declared_allergens": self.dishes_with_no_declared_allergens,
            "allergens_imported": self.allergens_imported,
            "dish_allergen_links": self.dish_allergen_links,
            "intents_found": self.intents_found,
            "records_skipped": self.records_skipped,
            "warning_count": len(self.warnings),
            "error_count": len(self.errors),
            "warnings": self.warnings,
            "errors": self.errors,
            "status": self.status,
        }


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _clean_str(value: Any) -> str | None:
    if isinstance(value, str):
        stripped = value.strip()
        return stripped if stripped else None
    return None


def _parse_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        lower = value.strip().lower()
        if lower in ("true", "1", "yes"):
            return True
        if lower in ("false", "0", "no"):
            return False
    return None


def _parse_int(value: Any, min_val: int | None = None, max_val: int | None = None) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    if isinstance(value, float) and parsed != value:
        return None
    if min_val is not None and parsed < min_val:
        return None
    if max_val is not None and parsed > max_val:
        return None
    return parsed


def _parse_float(value: Any, min_val: float | None = None, max_val: float | None = None) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if min_val is not None and parsed < min_val:
        return None
    if max_val is not None and parsed > max_val:
        return None
    return parsed


def _allergen_display_name(code: str) -> str:
    return ALLERGEN_DISPLAY_NAMES.get(code, code.replace("_", " ").title())


def _load_json_list(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(f"Required dataset file not found: {path}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError(f"Expected a JSON array in {path}, got {type(raw).__name__}")
    return raw


def _remove_sqlite_files(db_path: Path) -> None:
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(f"{db_path}{suffix}")
        if candidate.exists():
            candidate.unlink()


def _validate_restaurant(
    row: Any, index: int, seen_ids: set[str], warnings: list[str], errors: list[str]
) -> dict[str, Any] | None:
    if not isinstance(row, dict):
        errors.append(f"restaurants[{index}]: record is not a JSON object")
        return None

    rid = _clean_str(row.get("id"))
    if not rid:
        errors.append(f"restaurants[{index}]: missing or empty 'id'")
        return None
    if rid in seen_ids:
        errors.append(f"restaurants[{index}] ({rid}): duplicate restaurant id")
        return None

    name = _clean_str(row.get("name"))
    city = _clean_str(row.get("city"))
    cuisine = _clean_str(row.get("cuisine"))
    if not name or not city or not cuisine:
        errors.append(
            f"restaurants[{index}] ({rid}): missing required field(s) name/city/cuisine"
        )
        return None

    is_open = _parse_bool(row.get("is_open"))
    if is_open is None:
        errors.append(f"restaurants[{index}] ({rid}): invalid or missing 'is_open'")
        return None

    description = _clean_str(row.get("description"))
    if description is None:
        warnings.append(f"restaurant {rid}: missing description (stored as NULL)")

    lat = _parse_float(row.get("lat"), -90.0, 90.0)
    lng = _parse_float(row.get("lng"), -180.0, 180.0)
    if row.get("lat") is not None and lat is None:
        warnings.append(f"restaurant {rid}: invalid lat '{row.get('lat')}' (stored as NULL)")
    if row.get("lng") is not None and lng is None:
        warnings.append(f"restaurant {rid}: invalid lng '{row.get('lng')}' (stored as NULL)")

    rating = _parse_float(row.get("rating"), 0.0, 5.0)
    if row.get("rating") is not None and rating is None:
        warnings.append(f"restaurant {rid}: invalid rating '{row.get('rating')}' (stored as NULL)")

    open_hours = _clean_str(row.get("open_hours"))
    if row.get("open_hours") is not None and open_hours is None:
        warnings.append(f"restaurant {rid}: empty/invalid open_hours (stored as NULL)")

    price_band = _parse_int(row.get("price_band"), 1, 4)
    if row.get("price_band") is not None and price_band is None:
        warnings.append(
            f"restaurant {rid}: invalid price_band '{row.get('price_band')}' (stored as NULL)"
        )

    seen_ids.add(rid)
    return {
        "id": rid,
        "name": name,
        "city": city,
        "cuisine": cuisine,
        "description": description,
        "lat": lat,
        "lng": lng,
        "rating": rating,
        "open_hours": open_hours,
        "is_open": int(is_open),
        "price_band": price_band,
    }


def _validate_dish(
    row: Any,
    index: int,
    seen_ids: set[str],
    valid_restaurant_ids: set[str],
    warnings: list[str],
    errors: list[str],
) -> tuple[dict[str, Any], list[str]] | None:
    if not isinstance(row, dict):
        errors.append(f"dishes[{index}]: record is not a JSON object")
        return None

    did = _clean_str(row.get("id"))
    if not did:
        errors.append(f"dishes[{index}]: missing or empty 'id'")
        return None
    if did in seen_ids:
        errors.append(f"dishes[{index}] ({did}): duplicate dish id")
        return None

    restaurant_id = _clean_str(row.get("restaurant_id"))
    if not restaurant_id or restaurant_id not in valid_restaurant_ids:
        errors.append(
            f"dishes[{index}] ({did}): missing or unknown restaurant_id '{restaurant_id}'"
        )
        return None

    name = _clean_str(row.get("name"))
    if not name:
        errors.append(f"dishes[{index}] ({did}): missing or empty 'name'")
        return None

    veg_type = _clean_str(row.get("veg_type"))
    if not veg_type or veg_type.lower() not in VALID_VEG_TYPES:
        errors.append(f"dishes[{index}] ({did}): invalid veg_type '{row.get('veg_type')}'")
        return None
    veg_type = veg_type.lower()

    jain_friendly = _parse_bool(row.get("jain_friendly"))
    if jain_friendly is None:
        errors.append(
            f"dishes[{index}] ({did}): invalid or missing jain_friendly '{row.get('jain_friendly')}'"
        )
        return None

    price = _parse_int(row.get("price"), min_val=0)
    if price is None:
        errors.append(f"dishes[{index}] ({did}): invalid or missing price '{row.get('price')}'")
        return None

    spice_level = _parse_int(row.get("spice_level"), min_val=0, max_val=5)
    if row.get("spice_level") is not None and spice_level is None:
        warnings.append(
            f"dish {did}: invalid spice_level '{row.get('spice_level')}' (stored as NULL)"
        )

    prep_minutes = _parse_int(row.get("prep_minutes"), min_val=0)
    if row.get("prep_minutes") is not None and prep_minutes is None:
        warnings.append(
            f"dish {did}: invalid prep_minutes '{row.get('prep_minutes')}' (stored as NULL)"
        )

    rating = _parse_float(row.get("rating"), 0.0, 5.0)
    if row.get("rating") is not None and rating is None:
        warnings.append(f"dish {did}: invalid rating '{row.get('rating')}' (stored as NULL)")

    # Conservative allergen parsing:
    # - Missing key, None, or non-list -> allergen_info_known = 0 (UNKNOWN, never allergen-free!)
    # - Malformed entry inside list -> allergen_info_known = 0 + warning
    # - Explicit valid list (including []) -> allergen_info_known = 1
    allergen_codes: list[str] = []
    if "allergens" not in row or row["allergens"] is None or not isinstance(row["allergens"], list):
        allergen_info_known = 0
        warnings.append(
            f"dish {did}: missing/unknown allergen info (allergen_info_known=0; NOT treated as allergen-free)"
        )
    else:
        allergen_info_known = 1
        seen_allergens: set[str] = set()
        for entry in row["allergens"]:
            cleaned = _clean_str(entry)
            if not cleaned:
                allergen_info_known = 0
                allergen_codes = []
                warnings.append(
                    f"dish {did}: malformed allergen entry '{entry}' (marked allergen_info_known=0)"
                )
                break
            code = cleaned.lower()
            if code not in seen_allergens:
                seen_allergens.add(code)
                allergen_codes.append(code)

    seen_ids.add(did)
    return (
        {
            "id": did,
            "restaurant_id": restaurant_id,
            "name": name,
            "veg_type": veg_type,
            "jain_friendly": int(jain_friendly),
            "spice_level": spice_level,
            "allergen_info_known": allergen_info_known,
            "price": price,
            "prep_minutes": prep_minutes,
            "rating": rating,
        },
        allergen_codes,
    )


def import_dataset(
    db_path: Path | str,
    dataset_dir: Path | str,
    rebuild: bool = False,
) -> ImportReport:
    """Run migrations and import restaurants, dishes, and normalized allergens into SQLite.

    When rebuild=True, deletes the existing database files first for a clean rebuild.
    When rebuild=False, upserts catalog records while preserving original IDs and user data.
    """
    db_file = Path(db_path)
    src_dir = Path(dataset_dir)
    mode = "rebuild" if rebuild else "upsert"
    started_at = _utc_now()

    report = ImportReport(
        db_path=str(db_file),
        source_dir=str(src_dir),
        mode=mode,
    )

    if rebuild and str(db_file) != ":memory:":
        _remove_sqlite_files(db_file)

    report.migrations_applied = run_migrations(db_file)

    restaurants_raw = _load_json_list(src_dir / "restaurants.json")
    dishes_raw = _load_json_list(src_dir / "dishes.json")

    intents_path = src_dir / "intents.json"
    if intents_path.is_file():
        intents_raw = json.loads(intents_path.read_text(encoding="utf-8"))
        if isinstance(intents_raw, list):
            report.intents_found = len(intents_raw)

    seen_rest_ids: set[str] = set()
    valid_restaurants: list[dict[str, Any]] = []
    for idx, row in enumerate(restaurants_raw):
        parsed = _validate_restaurant(row, idx, seen_rest_ids, report.warnings, report.errors)
        if parsed is not None:
            valid_restaurants.append(parsed)
        else:
            report.records_skipped += 1

    seen_dish_ids: set[str] = set()
    valid_dishes: list[tuple[dict[str, Any], list[str]]] = []
    for idx, row in enumerate(dishes_raw):
        parsed = _validate_dish(
            row, idx, seen_dish_ids, seen_rest_ids, report.warnings, report.errors
        )
        if parsed is not None:
            valid_dishes.append(parsed)
        else:
            report.records_skipped += 1

    all_allergen_codes: set[str] = set()
    for _, codes in valid_dishes:
        all_allergen_codes.update(codes)

    with connect(db_file) as conn:
        with transaction(conn):
            conn.executemany(
                """
                INSERT INTO restaurants (
                    id, name, city, cuisine, description, lat, lng, rating, open_hours, is_open, price_band
                ) VALUES (
                    :id, :name, :city, :cuisine, :description, :lat, :lng, :rating, :open_hours, :is_open, :price_band
                )
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    city = excluded.city,
                    cuisine = excluded.cuisine,
                    description = excluded.description,
                    lat = excluded.lat,
                    lng = excluded.lng,
                    rating = excluded.rating,
                    open_hours = excluded.open_hours,
                    is_open = excluded.is_open,
                    price_band = excluded.price_band,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now');
                """,
                valid_restaurants,
            )

            conn.executemany(
                """
                INSERT INTO allergens (code, display_name)
                VALUES (?, ?)
                ON CONFLICT(code) DO UPDATE SET display_name = excluded.display_name;
                """,
                [(code, _allergen_display_name(code)) for code in sorted(all_allergen_codes)],
            )

            dish_rows = [dish for dish, _ in valid_dishes]
            conn.executemany(
                """
                INSERT INTO dishes (
                    id, restaurant_id, name, veg_type, jain_friendly, spice_level,
                    allergen_info_known, price, prep_minutes, rating
                ) VALUES (
                    :id, :restaurant_id, :name, :veg_type, :jain_friendly, :spice_level,
                    :allergen_info_known, :price, :prep_minutes, :rating
                )
                ON CONFLICT(id) DO UPDATE SET
                    restaurant_id = excluded.restaurant_id,
                    name = excluded.name,
                    veg_type = excluded.veg_type,
                    jain_friendly = excluded.jain_friendly,
                    spice_level = excluded.spice_level,
                    allergen_info_known = excluded.allergen_info_known,
                    price = excluded.price,
                    prep_minutes = excluded.prep_minutes,
                    rating = excluded.rating,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now');
                """,
                dish_rows,
            )

            # Replace allergen links for imported dishes so updates stay exact.
            dish_ids = [(dish["id"],) for dish in dish_rows]
            conn.executemany("DELETE FROM dish_allergens WHERE dish_id = ?", dish_ids)

            link_rows = [
                (dish["id"], code)
                for dish, codes in valid_dishes
                for code in codes
            ]
            if link_rows:
                conn.executemany(
                    "INSERT INTO dish_allergens (dish_id, allergen_code) VALUES (?, ?)",
                    link_rows,
                )

            report.restaurants_imported = len(valid_restaurants)
            report.restaurants_closed = sum(1 for r in valid_restaurants if r["is_open"] == 0)
            report.dishes_imported = len(valid_dishes)
            report.dishes_with_unknown_allergens = sum(
                1 for d, _ in valid_dishes if d["allergen_info_known"] == 0
            )
            report.dishes_with_no_declared_allergens = sum(
                1 for d, codes in valid_dishes if d["allergen_info_known"] == 1 and not codes
            )
            report.allergens_imported = len(all_allergen_codes)
            report.dish_allergen_links = len(link_rows)
            report.status = (
                "completed_with_warnings"
                if (report.warnings or report.errors)
                else "success"
            )

            finished_at = _utc_now()
            conn.execute(
                """
                INSERT INTO import_runs (
                    started_at, finished_at, source_dir, mode,
                    restaurants_imported, dishes_imported, allergens_imported,
                    dish_allergen_links, records_skipped, warning_count, error_count,
                    warnings_json, errors_json, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    started_at,
                    finished_at,
                    str(src_dir),
                    mode,
                    report.restaurants_imported,
                    report.dishes_imported,
                    report.allergens_imported,
                    report.dish_allergen_links,
                    report.records_skipped,
                    len(report.warnings),
                    len(report.errors),
                    json.dumps(report.warnings),
                    json.dumps(report.errors),
                    report.status,
                ),
            )

    return report
