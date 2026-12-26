"""CLI seed command to initialize, migrate, or rebuild the Twiggy Genie SQLite database.

Usage (from backend/):
    python -m app.db.seed
    python -m app.db.seed --rebuild
    python -m app.db.seed --rebuild --json
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from app.core.config import get_settings
from app.db.importer import import_dataset


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Initialize, migrate, and seed the Twiggy Genie SQLite database."
    )
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Delete the existing SQLite database and rebuild it from scratch.",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="Override target SQLite database path (defaults to TWIGGY_DB_PATH).",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=None,
        help="Override dataset directory path (defaults to TWIGGY_DATASET_DIR).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output the import report as JSON.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    args = build_parser().parse_args(argv)
    db_path = args.db or settings.db_path
    dataset_dir = args.dataset or settings.dataset_dir

    report = import_dataset(db_path=db_path, dataset_dir=dataset_dir, rebuild=args.rebuild)

    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print("=== Twiggy Genie Database Seed Report ===")
        print(f"Status:                          {report.status}")
        print(f"Mode:                            {report.mode}")
        print(f"Database:                        {report.db_path}")
        print(f"Source dataset:                  {report.source_dir}")
        print(f"Migrations applied:              {report.migrations_applied or 'none (up to date)'}")
        print(f"Restaurants imported:            {report.restaurants_imported} (closed: {report.restaurants_closed})")
        print(f"Dishes imported:                 {report.dishes_imported}")
        print(f"  - No declared allergens ([]):  {report.dishes_with_no_declared_allergens}")
        print(f"  - Unknown allergen info:       {report.dishes_with_unknown_allergens}")
        print(f"Allergens (lookup table):        {report.allergens_imported}")
        print(f"Dish-allergen links:             {report.dish_allergen_links}")
        print(f"Eval intents found (not seeded): {report.intents_found}")
        print(f"Records skipped:                 {report.records_skipped}")
        print(f"Warnings:                        {len(report.warnings)}")
        print(f"Errors:                          {len(report.errors)}")
        if report.warnings:
            print("\nWarnings:")
            for warning in report.warnings[:20]:
                print(f"  - {warning}")
        if report.errors:
            print("\nErrors:")
            for error in report.errors[:20]:
                print(f"  - {error}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
