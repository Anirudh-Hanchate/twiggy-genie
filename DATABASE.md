# Twiggy Genie — Database Schema & Ingestion Guide

This document describes the normalized SQLite schema, dataset field mapping, missing-data policies, migrations, and seeding commands for Twiggy Genie.

## 1. Source Dataset Inspection Summary

All files in [`dataset/`](dataset/) were inspected and cross-checked:

| File | Records | Purpose | Notes |
| --- | ---: | --- | --- |
| `restaurants.json` / `restaurants.csv` | 120 | Restaurants across 6 cities (20 each) | JSON and CSV match identically (0 mismatches). 9 closed (`is_open: false`). 8 contain prompt-injection strings in `description`. |
| `dishes.json` / `dishes.csv` | 3,000 | Dishes (25 per restaurant) | JSON and CSV match identically (0 mismatches). 0 orphan records. 739 duplicate dish names within the same restaurant (always keyed by `id`). |
| `intents.json` | 40 | Evaluation test cases (`M6`) | Used for end-to-end evals; **not** seeded into commerce tables. |
| `README.md` | — | Dataset notes | Documents ID preservation (`R001`, `D0001`), ETA formula, closed-restaurant rule, prompt injections, and `M6` eval requirement. |

### Available vs. Absent Fields

| Domain Concept | Status in Dataset | Storage |
| --- | --- | --- |
| Restaurants | Present (`id`, `name`, `city`, `cuisine`, `description`, `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band`) | `restaurants` |
| Menus / Food items | Present (`id`, `restaurant_id`, `name`, `veg_type`, `jain_friendly`, `spice_level`, `allergens`, `price`, `prep_minutes`, `rating`) | `dishes` |
| Prices | Present (integer rupees, ₹92–₹706) | `dishes.price` |
| Dietary labels | Present (`veg_type`: `veg`/`egg`/`nonveg`; `jain_friendly`: bool) | `dishes.veg_type`, `dishes.jain_friendly` |
| Spice level | Present (**`0`–`5`**, even though `dataset/README.md` says `1`–`5`) | `dishes.spice_level` |
| Allergens | Present (7 codes: `dairy`, `egg`, `gluten`, `peanut`, `shellfish`, `soy`, `tree_nut`) | `allergens` + `dish_allergens` |
| Prep time | Present (10–30 minutes) | `dishes.prep_minutes` |
| Categories (e.g., Starters/Mains) | **Not in dataset** | Not invented |
| Ingredients list | **Not in dataset** | Not invented |
| Precomputed delivery ETA | **Not in dataset** | Computed dynamically from `prep_minutes` + distance between restaurant `(lat, lng)` and user address `(lat, lng)`; stored as `NULL` when coordinates are absent |

---

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
    restaurants ||--o{ dishes : offers
    dishes ||--o{ dish_allergens : declares
    allergens ||--o{ dish_allergens : tagged_on
    users ||--o{ addresses : saves
    users ||--o{ auth_tokens : owns
    users ||--o| carts : has
    restaurants ||--o{ carts : active_for
    carts ||--o{ cart_items : contains
    dishes ||--o{ cart_items : added_as
    users ||--o{ order_confirmations : requests
    addresses ||--o{ order_confirmations : delivers_to
    users ||--o{ orders : places
    restaurants ||--o{ orders : fulfills
    orders ||--o{ order_items : contains
    dishes ||--o{ order_items : snapshots
```

---

## 3. Tables & Relationships

### Catalog Tables (Seeded from `dataset/`)
- **`restaurants`**: Primary key `id` (preserved as `R001`–`R120`). Tracks `city`, `cuisine`, raw `description`, coordinates (`lat`, `lng`), `rating` (0–5), `open_hours`, `is_open` (0/1), and `price_band` (1–4). Indexed on `city`, `cuisine`, `is_open`.
- **`dishes`**: Primary key `id` (preserved as `D0001`–`D3000`). Foreign key `restaurant_id → restaurants.id` (`ON DELETE CASCADE`). Enforces `veg_type IN ('veg', 'egg', 'nonveg')`, `spice_level BETWEEN 0 AND 5`, `price >= 0`, `prep_minutes >= 0`, `rating BETWEEN 0 AND 5`.
- **`allergens`**: Lookup table keyed by normalized allergen `code` with human-readable `display_name`.
- **`dish_allergens`**: Join table `(dish_id, allergen_code)` with FKs to `dishes.id` and `allergens.code`.

### Conservative Allergen Safety Design
`dishes.allergen_info_known` (`0` or `1`) explicitly distinguishes:
- **`allergen_info_known = 1` with 0 rows in `dish_allergens`**: source explicitly declared `"allergens": []`.
- **`allergen_info_known = 0`**: source was missing, `null`, non-list, or contained a malformed allergen entry. **Must never be treated as allergen-free.**

### Commerce & Auth Tables (Ready for Backend Services & MCP)
- **`users`**: User accounts, preferences (`city`, `diet`, `allergens_json`, `budget`).
- **`addresses`**: User delivery addresses with optional `lat`/`lng` used for real ETA calculation.
- **`auth_tokens`**: Hashed per-user API/MCP tokens (`token_hash` unique, revocable via `revoked_at`).
- **`carts`** & **`cart_items`**: One active single-restaurant cart per user (`UNIQUE(user_id)` on `carts`, `UNIQUE(cart_id, dish_id)` on `cart_items`).
- **`order_confirmations`**: Server-issued confirmation tokens before order placement, with `requires_high_value_confirm` for orders > ₹2,000.
- **`orders`** & **`order_items`**: Immutable historical order snapshots (`dish_name_snapshot`, `unit_price_snapshot`, `allergen_info_known_snapshot`, `allergens_snapshot_json`), status tracking (`confirmed`, `preparing`, `out_for_delivery`, `delivered`, `cancelled`), and nullable `eta_minutes` / `eta_basis`.

### Operations Tables
- **`schema_migrations`**: Tracks applied SQL migration versions and SHA-256 checksums. Rejects edited migrations to keep history tamper-evident.
- **`import_runs`**: Audit log of every dataset import (mode, timestamps, counts imported/skipped, warnings, errors, status).

---

## 4. Missing & Malformed Data Policy

The importer ([backend/app/db/importer.py](backend/app/db/importer.py)) **never silently invents data**:
- Invalid/missing required fields (`id`, `name`, `city`, `cuisine`, `is_open`, `restaurant_id`, `veg_type`, `jain_friendly`, `price`), duplicate IDs, and orphan foreign keys are **skipped and logged as errors** in `import_runs`.
- Invalid/missing optional fields (`description`, `lat`, `lng`, `rating`, `open_hours`, `price_band`, `spice_level`, `prep_minutes`) are **stored as `NULL` and logged as warnings**.
- Missing, `null`, or malformed `allergens` values set **`allergen_info_known = 0`** with a warning.
- Restaurant `description` values (including prompt-injection payloads in `R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`) are preserved verbatim as untrusted data so downstream AI defenses can be evaluated honestly.

---

## 5. Migrations & Seed Commands

Migrations live in `backend/app/db/migrations/` and run automatically and idempotently via `app.db.migrator.run_migrations()`.

From `backend/`:

```bash
# Idempotent migrate + upsert seed (preserves existing user/order rows)
python -m app.db.seed

# Clean rebuild (deletes SQLite DB + WAL/SHM files, migrates, re-seeds)
python -m app.db.seed --rebuild

# Print machine-readable JSON report
python -m app.db.seed --rebuild --json
```

Environment variables (optional):
- `TWIGGY_DB_PATH` — path to SQLite database (default: `backend/data/twiggy.db`).
- `TWIGGY_DATASET_DIR` — path to dataset directory (default: `dataset/`).
- `TWIGGY_LOG_LEVEL` — logging level (default: `INFO`).

---

## 6. Verification Tests

Run from `backend/`:

```bash
python -m unittest discover -s tests -v
```
