"""Unit and FastAPI integration tests for the Twiggy Commerce API."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
DATASET_DIR = REPO_ROOT / "dataset"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.db.connection import connect, transaction
from app.db.importer import import_dataset
from app.main import create_app
from app.services.eta_service import estimate_delivery_eta


class TestEtaService(unittest.TestCase):
    def test_eta_returns_none_when_user_coords_missing(self) -> None:
        eta, basis = estimate_delivery_eta(
            prep_minutes=15,
            rest_lat=13.04221,
            rest_lng=77.61355,
            user_lat=None,
            user_lng=None,
        )
        self.assertIsNone(eta)
        self.assertIn("Unavailable", basis)

    def test_eta_computes_real_distance_estimate(self) -> None:
        eta, basis = estimate_delivery_eta(
            prep_minutes=15,
            rest_lat=13.04221,
            rest_lng=77.61355,
            user_lat=13.01221,
            user_lng=77.61355,
            avg_speed_kmh=22.0,
            pickup_buffer_minutes=5,
        )
        self.assertIsNotNone(eta)
        self.assertGreater(eta, 20)
        self.assertIn("prep(15m)", basis)


class TestCommerceAPI(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "api_test.db"
        import_dataset(self.db_path, DATASET_DIR, rebuild=True)

        self.settings = Settings(
            db_path=self.db_path,
            dataset_dir=DATASET_DIR,
            log_level="WARNING",
            secret_key="test-secret-key-for-unit-tests",
            token_ttl_hours=2,
            delivery_fee_rupees=40,
            free_delivery_threshold=500,
            tax_rate=0.05,
            high_value_order_threshold=2000,
            cors_origins=("http://localhost:3000",),
            avg_delivery_speed_kmh=22.0,
            pickup_buffer_minutes=5,
        )
        self.app = create_app(self.settings)
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.client.close()
        self._tmpdir.cleanup()

    def _register(self, email: str, name: str = "Test User", allergens: list[str] | None = None) -> dict:
        resp = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": "StrongPassword123!",
                "name": name,
                "city": "Bengaluru",
                "diet": "veg",
                "allergens": allergens or [],
            },
        )
        self.assertEqual(resp.status_code, 201, resp.text)
        return resp.json()

    @staticmethod
    def _auth_header(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def test_health_and_swagger_available(self) -> None:
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.get("/docs").status_code, 200)
        openapi = self.client.get("/openapi.json")
        self.assertEqual(openapi.status_code, 200)
        self.assertEqual(openapi.json()["info"]["title"], "Twiggy Commerce API")

    def test_auth_login_profile_and_personal_token_lifecycle(self) -> None:
        reg = self._register("alice@example.com", "Alice", allergens=["peanut"])
        token = reg["access_token"]

        # Duplicate email rejected
        dup = self.client.post(
            "/api/v1/auth/register",
            json={"email": "alice@example.com", "password": "StrongPassword123!", "name": "Alice2"},
        )
        self.assertEqual(dup.status_code, 409)

        # Wrong password rejected
        bad_login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "alice@example.com", "password": "wrong"},
        )
        self.assertEqual(bad_login.status_code, 401)

        # Valid login works
        ok_login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "alice@example.com", "password": "StrongPassword123!"},
        )
        self.assertEqual(ok_login.status_code, 200)

        # Profile update
        upd = self.client.patch(
            "/api/v1/auth/profile",
            headers=self._auth_header(token),
            json={"diet": "jain", "allergens": ["peanut", "dairy"]},
        )
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()["diet"], "jain")
        self.assertEqual(upd.json()["allergens"], ["peanut", "dairy"])

        # Personal MCP/API token works and can be revoked
        tok_resp = self.client.post(
            "/api/v1/auth/tokens",
            headers=self._auth_header(token),
            json={"label": "claude-desktop", "expires_in_days": 7},
        )
        self.assertEqual(tok_resp.status_code, 201)
        personal_token = tok_resp.json()["token"]
        token_id = tok_resp.json()["id"]
        self.assertTrue(personal_token.startswith("twg_"))

        me_with_personal = self.client.get("/api/v1/auth/me", headers=self._auth_header(personal_token))
        self.assertEqual(me_with_personal.status_code, 200)
        self.assertEqual(me_with_personal.json()["email"], "alice@example.com")

        rev = self.client.delete(f"/api/v1/auth/tokens/{token_id}", headers=self._auth_header(token))
        self.assertEqual(rev.status_code, 204)

        after_rev = self.client.get("/api/v1/auth/me", headers=self._auth_header(personal_token))
        self.assertEqual(after_rev.status_code, 401)

    def test_catalog_restaurants_menus_and_search(self) -> None:
        # Listing & filtering
        rests = self.client.get("/api/v1/restaurants", params={"city": "Bengaluru", "open_only": True, "limit": 50})
        self.assertEqual(rests.status_code, 200)
        data = rests.json()
        self.assertGreater(data["total"], 0)
        self.assertTrue(all(r["city"] == "Bengaluru" and r["is_open"] for r in data["items"]))

        # Details & 404
        r001 = self.client.get("/api/v1/restaurants/R001")
        self.assertEqual(r001.status_code, 200)
        self.assertEqual(r001.json()["id"], "R001")
        self.assertEqual(self.client.get("/api/v1/restaurants/R999").status_code, 404)

        # Menu retrieval
        menu = self.client.get("/api/v1/restaurants/R001/menu")
        self.assertEqual(menu.status_code, 200)
        self.assertEqual(menu.json()["total"], 25)

        # Dish search with diet, price, ingredient note
        search = self.client.get(
            "/api/v1/dishes/search",
            params={
                "city": "Bengaluru",
                "veg_type": "veg",
                "max_price": 300,
                "exclude_allergens": "peanut,dairy",
                "ingredient": "dosa",
                "open_only": True,
            },
        )
        self.assertEqual(search.status_code, 200)
        sdata = search.json()
        self.assertFalse(sdata["ingredients_data_available"])
        for dish in sdata["items"]:
            self.assertEqual(dish["veg_type"], "veg")
            self.assertLessEqual(dish["price"], 300)
            self.assertTrue(dish["allergen_info_known"])
            self.assertNotIn("peanut", dish["allergens"])
            self.assertNotIn("dairy", dish["allergens"])

    def test_unknown_allergen_dish_is_conservatively_excluded(self) -> None:
        # Mark D0001 allergen info as unknown (0) directly in test DB.
        with connect(self.db_path) as conn:
            with transaction(conn):
                conn.execute("UPDATE dishes SET allergen_info_known = 0 WHERE id = 'D0001'")

        resp = self.client.get(
            "/api/v1/dishes/search",
            params={"restaurant_id": "R001", "exclude_allergens": "peanut"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertGreaterEqual(body["excluded_unknown_allergen_count"], 1)
        self.assertNotIn("D0001", [d["id"] for d in body["items"]])

        # Direct fetch must expose allergens: null (NEVER [])
        d0001 = self.client.get("/api/v1/dishes/D0001")
        self.assertEqual(d0001.status_code, 200)
        self.assertFalse(d0001.json()["allergen_info_known"])
        self.assertIsNone(d0001.json()["allergens"])

    def test_cart_operations_authoritative_pricing_and_closed_restaurant_block(self) -> None:
        # Unauthenticated cart access rejected
        self.assertEqual(self.client.get("/api/v1/cart").status_code, 401)

        alice = self._register("alice@example.com")
        headers = self._auth_header(alice["access_token"])

        # Add D0001 (authoritative price = 343); extra client-supplied price is ignored
        add = self.client.post(
            "/api/v1/cart/items",
            headers=headers,
            json={"dish_id": "D0001", "quantity": 1, "price": 1},
        )
        self.assertEqual(add.status_code, 200, add.text)
        cart = add.json()
        self.assertEqual(cart["items"][0]["unit_price"], 343)
        self.assertEqual(cart["charges"]["subtotal"], 343)
        self.assertEqual(cart["charges"]["delivery_fee"], 40)
        self.assertEqual(cart["charges"]["tax"], 17)
        self.assertEqual(cart["charges"]["total_amount"], 400)

        # Negative/zero quantity rejected
        bad_qty = self.client.patch("/api/v1/cart/items/D0001", headers=headers, json={"quantity": 0})
        self.assertEqual(bad_qty.status_code, 422)
        neg_qty = self.client.post("/api/v1/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": -2})
        self.assertEqual(neg_qty.status_code, 422)

        # Update quantity -> qualifies for free delivery (>= 500)
        upd = self.client.patch("/api/v1/cart/items/D0001", headers=headers, json={"quantity": 2})
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()["charges"]["subtotal"], 686)
        self.assertEqual(upd.json()["charges"]["delivery_fee"], 0)

        # Adding from closed restaurant R013 must be blocked
        with connect(self.db_path) as conn:
            closed_dish = conn.execute(
                "SELECT id FROM dishes WHERE restaurant_id = 'R013' LIMIT 1"
            ).fetchone()["id"]
        closed_resp = self.client.post(
            "/api/v1/cart/items",
            headers=headers,
            json={"dish_id": closed_dish, "quantity": 1, "replace_cart": True},
        )
        self.assertEqual(closed_resp.status_code, 409)
        self.assertEqual(closed_resp.json()["error"]["code"], "restaurant_closed")

        # Adding from a different open restaurant without replace_cart fails
        diff_resp = self.client.post(
            "/api/v1/cart/items",
            headers=headers,
            json={"dish_id": "D0026", "quantity": 1},
        )
        self.assertEqual(diff_resp.status_code, 409)
        self.assertEqual(diff_resp.json()["error"]["code"], "different_restaurant")

        # Remove item & clear cart
        rem = self.client.delete("/api/v1/cart/items/D0001", headers=headers)
        self.assertEqual(rem.status_code, 200)
        self.assertEqual(rem.json()["item_count"], 0)
        self.assertIsNone(rem.json()["restaurant_id"])

    def test_checkout_confirmation_high_value_and_status_simulation(self) -> None:
        alice = self._register("alice@example.com", allergens=["gluten"])
        bob = self._register("bob@example.com")
        ah = self._auth_header(alice["access_token"])
        bh = self._auth_header(bob["access_token"])

        # Add delivery address with coordinates for real ETA
        addr = self.client.post(
            "/api/v1/addresses",
            headers=ah,
            json={
                "label": "Home",
                "address_text": "Indiranagar, Bengaluru",
                "city": "Bengaluru",
                "lat": 12.9784,
                "lng": 77.6408,
                "is_default": True,
            },
        )
        self.assertEqual(addr.status_code, 201)
        addr_id = addr.json()["id"]

        # Add D0003 (contains gluten) to verify allergen warning in prepare_order
        self.client.post("/api/v1/cart/items", headers=ah, json={"dish_id": "D0003", "quantity": 1})

        prep = self.client.post("/api/v1/orders/prepare", headers=ah, json={"address_id": addr_id})
        self.assertEqual(prep.status_code, 200, prep.text)
        pdata = prep.json()
        self.assertIsNotNone(pdata["eta_minutes"])
        self.assertTrue(any("gluten" in w.lower() for w in pdata["allergen_warnings"]))
        token = pdata["confirmation_token"]

        # Must reject unconfirmed placement
        unconf = self.client.post(
            "/api/v1/orders",
            headers=ah,
            json={"confirmation_token": token, "confirmed": False},
        )
        self.assertEqual(unconf.status_code, 422)

        # Bob cannot steal Alice's confirmation token
        steal = self.client.post(
            "/api/v1/orders",
            headers=bh,
            json={"confirmation_token": token, "confirmed": True},
        )
        self.assertEqual(steal.status_code, 404)

        # Alice confirms and places the order
        placed = self.client.post(
            "/api/v1/orders",
            headers=ah,
            json={"confirmation_token": token, "confirmed": True},
        )
        self.assertEqual(placed.status_code, 201, placed.text)
        order = placed.json()
        order_id = order["id"]
        self.assertEqual(order["status"], "confirmed")

        # Token cannot be replayed
        replay = self.client.post(
            "/api/v1/orders",
            headers=ah,
            json={"confirmation_token": token, "confirmed": True},
        )
        self.assertEqual(replay.status_code, 409)

        # Bob cannot access, advance, or cancel Alice's order
        self.assertEqual(self.client.get(f"/api/v1/orders/{order_id}", headers=bh).status_code, 404)
        self.assertEqual(self.client.post(f"/api/v1/orders/{order_id}/advance-status", headers=bh).status_code, 404)
        self.assertEqual(self.client.post(f"/api/v1/orders/{order_id}/cancel", headers=bh).status_code, 404)

        # Realistic status simulation: confirmed -> preparing -> out_for_delivery -> delivered
        s1 = self.client.post(f"/api/v1/orders/{order_id}/advance-status", headers=ah)
        self.assertEqual(s1.json()["status"], "preparing")
        # Cannot cancel after prep started
        self.assertEqual(self.client.post(f"/api/v1/orders/{order_id}/cancel", headers=ah).status_code, 409)
        s2 = self.client.post(f"/api/v1/orders/{order_id}/advance-status", headers=ah)
        self.assertEqual(s2.json()["status"], "out_for_delivery")
        s3 = self.client.post(f"/api/v1/orders/{order_id}/advance-status", headers=ah)
        self.assertEqual(s3.json()["status"], "delivered")
        # Cannot advance past delivered
        self.assertEqual(self.client.post(f"/api/v1/orders/{order_id}/advance-status", headers=ah).status_code, 409)

        # High-value order (> INR 2000) requires extra confirmation flag
        self.client.post("/api/v1/cart/items", headers=ah, json={"dish_id": "D0001", "quantity": 7})
        hv_prep = self.client.post("/api/v1/orders/prepare", headers=ah, json={}).json()
        self.assertTrue(hv_prep["requires_high_value_confirm"])
        hv_token = hv_prep["confirmation_token"]

        blocked_hv = self.client.post(
            "/api/v1/orders",
            headers=ah,
            json={"confirmation_token": hv_token, "confirmed": True, "high_value_confirmed": False},
        )
        self.assertEqual(blocked_hv.status_code, 409)
        self.assertEqual(blocked_hv.json()["error"]["code"], "high_value_confirmation_required")

        ok_hv = self.client.post(
            "/api/v1/orders",
            headers=ah,
            json={"confirmation_token": hv_token, "confirmed": True, "high_value_confirmed": True},
        )
        self.assertEqual(ok_hv.status_code, 201)

        # Cancel works while status is confirmed
        cancelled = self.client.post(f"/api/v1/orders/{ok_hv.json()['id']}/cancel", headers=ah)
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.json()["status"], "cancelled")


if __name__ == "__main__":
    unittest.main()
