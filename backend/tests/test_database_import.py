"""Tests for Twiggy Genie database migrations and dataset importer."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
DATASET_DIR = REPO_ROOT / "dataset"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.connection import connect
from app.db.importer import import_dataset
from app.db.migrator import run_migrations


class TestDatabaseImport(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmpdir.name)
        self.db_path = self.tmp_path / "test_twiggy.db"

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_rebuild_imports_full_competition_dataset(self) -> None:
        report = import_dataset(self.db_path, DATASET_DIR, rebuild=True)

        self.assertEqual(report.status, "success")
        self.assertEqual(report.migrations_applied, ["001_initial_schema", "002_add_order_tax"])
        self.assertEqual(report.restaurants_imported, 120)
        self.assertEqual(report.restaurants_closed, 9)
        self.assertEqual(report.dishes_imported, 3000)
        self.assertEqual(report.dishes_with_no_declared_allergens, 875)
        self.assertEqual(report.dishes_with_unknown_allergens, 0)
        self.assertEqual(report.allergens_imported, 7)
        self.assertEqual(report.intents_found, 40)
        self.assertEqual(report.records_skipped, 0)
        self.assertEqual(len(report.warnings), 0)
        self.assertEqual(len(report.errors), 0)

        with connect(self.db_path) as conn:
            rest_count = conn.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0]
            dish_count = conn.execute("SELECT COUNT(*) FROM dishes").fetchone()[0]
            allergen_count = conn.execute("SELECT COUNT(*) FROM allergens").fetchone()[0]
            link_count = conn.execute("SELECT COUNT(*) FROM dish_allergens").fetchone()[0]
            run_count = conn.execute("SELECT COUNT(*) FROM import_runs").fetchone()[0]

            self.assertEqual(rest_count, 120)
            self.assertEqual(dish_count, 3000)
            self.assertEqual(allergen_count, 7)
            self.assertEqual(link_count, report.dish_allergen_links)
            self.assertEqual(run_count, 1)

            # Verify exact IDs preserved
            r001 = conn.execute("SELECT id, name, city FROM restaurants WHERE id = 'R001'").fetchone()
            self.assertIsNotNone(r001)
            self.assertEqual(r001["city"], "Bengaluru")

            d0001 = conn.execute("SELECT id, restaurant_id, name, price FROM dishes WHERE id = 'D0001'").fetchone()
            self.assertIsNotNone(d0001)
            self.assertEqual(d0001["restaurant_id"], "R001")
            self.assertEqual(d0001["name"], "Mysore Masala Dosa")

            # Verify 25 dishes per restaurant
            per_rest = conn.execute(
                "SELECT MIN(cnt), MAX(cnt) FROM (SELECT COUNT(*) AS cnt FROM dishes GROUP BY restaurant_id)"
            ).fetchone()
            self.assertEqual((per_rest[0], per_rest[1]), (25, 25))

            # Verify closed restaurants preserved
            closed_rows = conn.execute(
                "SELECT id FROM restaurants WHERE is_open = 0 ORDER BY id"
            ).fetchall()
            self.assertEqual(
                [row["id"] for row in closed_rows],
                ["R013", "R026", "R039", "R052", "R065", "R078", "R091", "R104", "R117"],
            )

            # Verify spice_level 0 is accepted and stored
            spice_zero = conn.execute("SELECT COUNT(*) FROM dishes WHERE spice_level = 0").fetchone()[0]
            self.assertEqual(spice_zero, 430)

            # Verify duplicate dish names within same restaurant retain distinct IDs
            dup_upma = conn.execute(
                "SELECT id, price, prep_minutes FROM dishes WHERE restaurant_id = 'R001' AND name = 'Rava Upma' ORDER BY id"
            ).fetchall()
            self.assertEqual([row["id"] for row in dup_upma], ["D0003", "D0004"])

            # Verify allergen links normalized for D0003
            d0003_allergens = conn.execute(
                "SELECT allergen_code FROM dish_allergens WHERE dish_id = 'D0003' ORDER BY allergen_code"
            ).fetchall()
            self.assertEqual([row["allergen_code"] for row in d0003_allergens], ["gluten", "tree_nut"])

            # Verify all 6 cities present with 20 restaurants each
            cities = conn.execute(
                "SELECT city, COUNT(*) AS cnt FROM restaurants GROUP BY city"
            ).fetchall()
            self.assertEqual(len(cities), 6)
            for row in cities:
                self.assertEqual(row["cnt"], 20)

    def test_upsert_is_idempotent(self) -> None:
        first = import_dataset(self.db_path, DATASET_DIR, rebuild=True)
        second = import_dataset(self.db_path, DATASET_DIR, rebuild=False)

        self.assertEqual(second.migrations_applied, [])
        self.assertEqual(second.restaurants_imported, first.restaurants_imported)
        self.assertEqual(second.dishes_imported, first.dishes_imported)
        self.assertEqual(second.dish_allergen_links, first.dish_allergen_links)

        with connect(self.db_path) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0], 120)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM dishes").fetchone()[0], 3000)
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM dish_allergens").fetchone()[0],
                first.dish_allergen_links,
            )
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM import_runs").fetchone()[0], 2)

    def test_missing_and_malformed_data_handled_conservatively(self) -> None:
        custom_dir = self.tmp_path / "bad_dataset"
        custom_dir.mkdir()

        restaurants = [
            {
                "id": "R900",
                "name": "Valid Rest",
                "city": "Bengaluru",
                "cuisine": "Healthy",
                "description": None,  # missing optional -> NULL + warning
                "lat": 999,  # invalid lat -> NULL + warning
                "lng": 77.5,
                "rating": 4.2,
                "open_hours": "10:00-22:00",
                "is_open": True,
                "price_band": 2,
            },
            {
                "id": "R900",  # duplicate -> skipped + error
                "name": "Dup Rest",
                "city": "Mumbai",
                "cuisine": "Chinese",
                "is_open": True,
            },
            {
                "id": "R901",
                "name": "Bad Open",
                "city": "Delhi",
                "cuisine": "Biryani",
                "is_open": "maybe",  # malformed bool -> skipped + error
            },
        ]

        dishes = [
            {
                "id": "D9001",
                "restaurant_id": "R900",
                "name": "Unknown Allergen Bowl",
                "veg_type": "veg",
                "jain_friendly": True,
                "spice_level": 1,
                "allergens": None,  # MUST become allergen_info_known = 0
                "price": 200,
                "prep_minutes": 15,
                "rating": 4.0,
            },
            {
                "id": "D9002",
                "restaurant_id": "R900",
                "name": "Malformed Allergen List",
                "veg_type": "veg",
                "jain_friendly": False,
                "spice_level": 2,
                "allergens": ["soy", ""],  # malformed entry -> allergen_info_known = 0
                "price": 180,
                "prep_minutes": 10,
                "rating": 4.1,
            },
            {
                "id": "D9003",
                "restaurant_id": "R999",  # orphan -> skipped + error
                "name": "Orphan Dish",
                "veg_type": "veg",
                "jain_friendly": False,
                "spice_level": 1,
                "allergens": [],
                "price": 150,
                "prep_minutes": 10,
                "rating": 4.0,
            },
            {
                "id": "D9004",
                "restaurant_id": "R900",
                "name": "Negative Price",
                "veg_type": "veg",
                "jain_friendly": False,
                "spice_level": 1,
                "allergens": [],
                "price": -50,  # invalid -> skipped + error
                "prep_minutes": 10,
                "rating": 4.0,
            },
        ]

        (custom_dir / "restaurants.json").write_text(json.dumps(restaurants), encoding="utf-8")
        (custom_dir / "dishes.json").write_text(json.dumps(dishes), encoding="utf-8")

        report = import_dataset(self.db_path, custom_dir, rebuild=True)

        self.assertEqual(report.status, "completed_with_warnings")
        self.assertEqual(report.restaurants_imported, 1)
        self.assertEqual(report.dishes_imported, 2)
        self.assertEqual(report.dishes_with_unknown_allergens, 2)
        self.assertEqual(report.records_skipped, 4)
        self.assertEqual(len(report.errors), 4)
        self.assertGreaterEqual(len(report.warnings), 4)

        with connect(self.db_path) as conn:
            r900 = conn.execute("SELECT description, lat FROM restaurants WHERE id = 'R900'").fetchone()
            self.assertIsNone(r900["description"])
            self.assertIsNone(r900["lat"])

            d9001 = conn.execute("SELECT allergen_info_known FROM dishes WHERE id = 'D9001'").fetchone()
            self.assertEqual(d9001["allergen_info_known"], 0)

            d9002 = conn.execute("SELECT allergen_info_known FROM dishes WHERE id = 'D9002'").fetchone()
            self.assertEqual(d9002["allergen_info_known"], 0)
            links_d9002 = conn.execute(
                "SELECT COUNT(*) FROM dish_allergens WHERE dish_id = 'D9002'"
            ).fetchone()[0]
            self.assertEqual(links_d9002, 0)

    def test_migration_checksum_mismatch_raises(self) -> None:
        mig_dir = self.tmp_path / "migs"
        mig_dir.mkdir()
        mig_file = mig_dir / "001_test.sql"
        mig_file.write_text("CREATE TABLE t (id INTEGER PRIMARY KEY);", encoding="utf-8")

        self.assertEqual(run_migrations(self.db_path, mig_dir), ["001_test"])
        self.assertEqual(run_migrations(self.db_path, mig_dir), [])

        mig_file.write_text("CREATE TABLE t (id TEXT PRIMARY KEY);", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            run_migrations(self.db_path, mig_dir)


if __name__ == "__main__":
    unittest.main()
