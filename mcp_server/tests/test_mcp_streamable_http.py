"""End-to-end tests using the official MCP ClientSession over Streamable HTTP transport."""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

import httpx2

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
DATASET_DIR = REPO_ROOT / "dataset"

for p in (str(REPO_ROOT), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.core.config import Settings
from app.db.connection import connect
from app.db.importer import import_dataset
from app.services import auth_service
from mcp_server.server import create_mcp_app

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_restaurant",
    "get_menu",
    "search_dishes",
    "get_dish",
    "get_user_profile",
    "get_cart",
    "add_to_cart",
    "update_cart_item",
    "remove_from_cart",
    "clear_cart",
    "prepare_order",
    "place_order",
    "list_orders",
    "get_order",
    "advance_order_status",
    "cancel_order",
}


def _parse_tool_result(result: Any) -> dict[str, Any]:
    """Extract JSON payload from an MCP CallToolResult."""
    if result.structured_content is not None:
        return result.structured_content
    for block in result.content:
        text = getattr(block, "text", None)
        if text:
            return json.loads(text)
    raise AssertionError(f"Could not parse MCP tool result: {result}")


async def _with_mcp_session(app, token: str, coro):
    """Run an async callback inside a real MCP ClientSession over Streamable HTTP."""
    transport = httpx2.ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx2.AsyncClient(
        transport=transport,
        base_url="http://mcp.test",
        headers=headers,
    ) as http_client:
        async with app.router.lifespan_context(app):
            async with streamable_http_client(
                "http://mcp.test/mcp", http_client=http_client
            ) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    return await coro(session)


class TestMCPStreamableHTTP(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "mcp_test.db"
        import_dataset(self.db_path, DATASET_DIR, rebuild=True)

        self.settings = Settings(
            db_path=self.db_path,
            dataset_dir=DATASET_DIR,
            log_level="WARNING",
            secret_key="mcp-test-secret-key",
            token_ttl_hours=2,
            delivery_fee_rupees=40,
            free_delivery_threshold=500,
            tax_rate=0.05,
            high_value_order_threshold=2000,
            cors_origins=("http://localhost:3000",),
            avg_delivery_speed_kmh=22.0,
            pickup_buffer_minutes=5,
        )

        # Create two isolated users with revocable personal MCP tokens
        alice = auth_service.register_user(
            self.db_path,
            self.settings,
            email="alice@example.com",
            password="StrongPassword123!",
            name="Alice",
            city="Bengaluru",
            diet="veg",
            allergens=["gluten"],
        )
        bob = auth_service.register_user(
            self.db_path,
            self.settings,
            email="bob@example.com",
            password="StrongPassword123!",
            name="Bob",
            city="Bengaluru",
            diet="nonveg",
            allergens=[],
        )
        self.alice_id = alice["user"]["id"]
        self.bob_id = bob["user"]["id"]

        auth_service.create_address(
            self.db_path,
            self.alice_id,
            label="Home",
            address_text="Indiranagar, Bengaluru",
            city="Bengaluru",
            lat=12.9784,
            lng=77.6408,
            is_default=True,
        )

        alice_tok = auth_service.create_personal_token(self.db_path, self.alice_id, label="mcp-alice")
        bob_tok = auth_service.create_personal_token(self.db_path, self.bob_id, label="mcp-bob")
        self.alice_token = alice_tok["token"]
        self.alice_token_id = alice_tok["id"]
        self.bob_token = bob_tok["token"]

        self.app = create_mcp_app(self.settings, stateless_http=True, json_response=True)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_health_and_auth_rejection(self) -> None:
        async def run():
            transport = httpx2.ASGITransport(app=self.app)
            async with httpx2.AsyncClient(transport=transport, base_url="http://mcp.test") as client:
                async with self.app.router.lifespan_context(self.app):
                    # Health endpoint is public
                    h = await client.get("/health")
                    self.assertEqual(h.status_code, 200)
                    self.assertEqual(h.json()["transport"], "streamable-http")

                    # Missing Bearer token -> 401
                    r1 = await client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
                    self.assertEqual(r1.status_code, 401)
                    self.assertIn("Bearer", r1.headers.get("www-authenticate", ""))

                    # Invalid token -> 401
                    r2 = await client.post(
                        "/mcp",
                        headers={"Authorization": "Bearer twg_invalid_token"},
                        json={"jsonrpc": "2.0", "id": 1, "method": "initialize"},
                    )
                    self.assertEqual(r2.status_code, 401)

                    # Revoked token -> 401
                    auth_service.revoke_personal_token(self.db_path, self.alice_id, self.alice_token_id)
                    r3 = await client.post(
                        "/mcp",
                        headers={"Authorization": f"Bearer {self.alice_token}"},
                        json={"jsonrpc": "2.0", "id": 1, "method": "initialize"},
                    )
                    self.assertEqual(r3.status_code, 401)

        asyncio.run(run())

    def test_all_mcp_tools_over_streamable_http(self) -> None:
        # Look up a dish from closed restaurant R013
        with connect(self.db_path) as conn:
            closed_dish_id = conn.execute(
                "SELECT id FROM dishes WHERE restaurant_id = 'R013' LIMIT 1"
            ).fetchone()["id"]

        async def run():
            transport = httpx2.ASGITransport(app=self.app)
            async with self.app.router.lifespan_context(self.app):
                # --- Alice's MCP session ---
                async with httpx2.AsyncClient(
                    transport=transport,
                    base_url="http://mcp.test",
                    headers={"Authorization": f"Bearer {self.alice_token}"},
                ) as alice_http:
                    async with streamable_http_client(
                        "http://mcp.test/mcp", http_client=alice_http
                    ) as (read, write):
                        async with ClientSession(read, write) as session:
                            await session.initialize()

                            # 1. Verify exact tool list & no user_id parameter
                            tools_res = await session.list_tools()
                            tool_names = {t.name for t in tools_res.tools}
                            self.assertEqual(tool_names, EXPECTED_TOOLS)
                            for t in tools_res.tools:
                                props = (t.input_schema or {}).get("properties", {})
                                self.assertNotIn("user_id", props, f"Tool {t.name} must not accept user_id")

                            # 2. Catalog tools
                            sr = _parse_tool_result(
                                await session.call_tool("search_restaurants", {"city": "Bengaluru", "open_only": True, "limit": 5})
                            )
                            self.assertTrue(sr["ok"])
                            self.assertGreater(sr["data"]["total"], 0)

                            gr = _parse_tool_result(
                                await session.call_tool("get_restaurant", {"restaurant_id": "R001"})
                            )
                            self.assertTrue(gr["ok"])
                            self.assertEqual(gr["data"]["id"], "R001")

                            gm = _parse_tool_result(
                                await session.call_tool("get_menu", {"restaurant_id": "R001"})
                            )
                            self.assertTrue(gm["ok"])
                            self.assertEqual(gm["data"]["total"], 25)

                            sd = _parse_tool_result(
                                await session.call_tool(
                                    "search_dishes",
                                    {"city": "Bengaluru", "veg_type": "veg", "exclude_allergens": ["gluten"], "max_price": 300},
                                )
                            )
                            self.assertTrue(sd["ok"])
                            self.assertGreater(sd["data"]["total"], 0)

                            gd = _parse_tool_result(
                                await session.call_tool("get_dish", {"dish_id": "D0001"})
                            )
                            self.assertTrue(gd["ok"])
                            self.assertEqual(gd["data"]["price"], 343)

                            # 3. Profile tool
                            prof = _parse_tool_result(await session.call_tool("get_user_profile", {}))
                            self.assertTrue(prof["ok"])
                            self.assertEqual(prof["data"]["profile"]["email"], "alice@example.com")

                            # 4. Cart tools
                            c0 = _parse_tool_result(await session.call_tool("get_cart", {}))
                            self.assertEqual(c0["data"]["item_count"], 0)

                            # Closed restaurant blocked
                            closed_err = _parse_tool_result(
                                await session.call_tool("add_to_cart", {"dish_id": closed_dish_id, "quantity": 1})
                            )
                            self.assertFalse(closed_err["ok"])
                            self.assertEqual(closed_err["error"]["code"], "restaurant_closed")

                            # Add D0003 (contains gluten) and D0001
                            c1 = _parse_tool_result(
                                await session.call_tool("add_to_cart", {"dish_id": "D0003", "quantity": 1})
                            )
                            self.assertTrue(c1["ok"])
                            self.assertEqual(c1["data"]["item_count"], 1)

                            c2 = _parse_tool_result(
                                await session.call_tool("update_cart_item", {"dish_id": "D0003", "quantity": 2})
                            )
                            self.assertTrue(c2["ok"])
                            self.assertEqual(c2["data"]["item_count"], 2)

                            c3 = _parse_tool_result(
                                await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
                            )
                            self.assertTrue(c3["ok"])
                            c4 = _parse_tool_result(
                                await session.call_tool("remove_from_cart", {"dish_id": "D0001"})
                            )
                            self.assertTrue(c4["ok"])
                            self.assertEqual(c4["data"]["item_count"], 2)

                            # 5. Prepare order -> allergen warning + real ETA + confirmation token
                            prep = _parse_tool_result(await session.call_tool("prepare_order", {}))
                            self.assertTrue(prep["ok"])
                            conf_token = prep["data"]["confirmation_token"]
                            self.assertIsNotNone(prep["data"]["eta_minutes"])
                            self.assertTrue(any("gluten" in w.lower() for w in prep["data"]["allergen_warnings"]))

                            # Unconfirmed placement MUST fail
                            unconf = _parse_tool_result(
                                await session.call_tool(
                                    "place_order",
                                    {"confirmation_token": conf_token, "confirmed": False},
                                )
                            )
                            self.assertFalse(unconf["ok"])
                            self.assertEqual(unconf["error"]["code"], "confirmation_required")

                            # Confirmed placement succeeds
                            placed = _parse_tool_result(
                                await session.call_tool(
                                    "place_order",
                                    {"confirmation_token": conf_token, "confirmed": True},
                                )
                            )
                            self.assertTrue(placed["ok"])
                            alice_order_id = placed["data"]["id"]
                            self.assertEqual(placed["data"]["status"], "confirmed")

                            # Order history & status simulation
                            lo = _parse_tool_result(await session.call_tool("list_orders", {}))
                            self.assertEqual(lo["data"]["total"], 1)

                            go = _parse_tool_result(
                                await session.call_tool("get_order", {"order_id": alice_order_id})
                            )
                            self.assertTrue(go["ok"])

                            adv = _parse_tool_result(
                                await session.call_tool("advance_order_status", {"order_id": alice_order_id})
                            )
                            self.assertEqual(adv["data"]["status"], "preparing")

                            # High-value order (> INR 2000) + cancel
                            await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 7})
                            hv = _parse_tool_result(await session.call_tool("prepare_order", {}))
                            self.assertTrue(hv["data"]["requires_high_value_confirm"])
                            hv_blocked = _parse_tool_result(
                                await session.call_tool(
                                    "place_order",
                                    {"confirmation_token": hv["data"]["confirmation_token"], "confirmed": True},
                                )
                            )
                            self.assertFalse(hv_blocked["ok"])
                            self.assertEqual(hv_blocked["error"]["code"], "high_value_confirmation_required")

                            hv_ok = _parse_tool_result(
                                await session.call_tool(
                                    "place_order",
                                    {
                                        "confirmation_token": hv["data"]["confirmation_token"],
                                        "confirmed": True,
                                        "high_value_confirmed": True,
                                    },
                                )
                            )
                            self.assertTrue(hv_ok["ok"])
                            cancelled = _parse_tool_result(
                                await session.call_tool("cancel_order", {"order_id": hv_ok["data"]["id"]})
                            )
                            self.assertEqual(cancelled["data"]["status"], "cancelled")

                            # Clear cart tool check
                            await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
                            cleared = _parse_tool_result(await session.call_tool("clear_cart", {}))
                            self.assertEqual(cleared["data"]["item_count"], 0)

                # --- Bob's MCP session (verify cross-user isolation) ---
                async with httpx2.AsyncClient(
                    transport=transport,
                    base_url="http://mcp.test",
                    headers={"Authorization": f"Bearer {self.bob_token}"},
                ) as bob_http:
                    async with streamable_http_client(
                        "http://mcp.test/mcp", http_client=bob_http
                    ) as (read, write):
                        async with ClientSession(read, write) as session:
                            await session.initialize()
                            bob_orders = _parse_tool_result(await session.call_tool("list_orders", {}))
                            self.assertEqual(bob_orders["data"]["total"], 0)

                            steal = _parse_tool_result(
                                await session.call_tool("get_order", {"order_id": alice_order_id})
                            )
                            self.assertFalse(steal["ok"])
                            self.assertEqual(steal["error"]["code"], "order_not_found")

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
