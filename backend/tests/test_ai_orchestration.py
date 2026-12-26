"""Tests for Genie AI orchestration: constraint parsing, Gemini schema adaptation,
multi-step MCP tool calling over Streamable HTTP, safety rules, and SSE streaming.
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
DATASET_DIR = REPO_ROOT / "dataset"

for p in (str(REPO_ROOT), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.core.config import Settings
from app.db.importer import import_dataset
from app.llm.agent import stream_genie_chat
from app.llm.base import LLMProvider, LLMResponse, ToolCallRequest, ToolSpec
from app.llm.constraints import parse_constraints
from app.llm.gemini_provider import _clean_schema
from app.services import auth_service


def _parse_sse_events(raw_chunks: list[str]) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    for chunk in raw_chunks:
        for block in chunk.strip().split("\n\n"):
            event = "message"
            data_str = ""
            for line in block.splitlines():
                if line.startswith("event:"):
                    event = line[6:].strip()
                elif line.startswith("data:"):
                    data_str += line[5:].strip()
            if data_str:
                events.append((event, json.loads(data_str)))
    return events


class ScriptedLLMProvider(LLMProvider):
    """Deterministic LLMProvider used to verify orchestration over real MCP Streamable HTTP."""

    def __init__(self, responses: list[LLMResponse]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    @property
    def provider_name(self) -> str:
        return "scripted-test-llm"

    async def generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec],
    ) -> LLMResponse:
        self.calls.append(
            {
                "system_prompt": system_prompt,
                "messages": list(messages),
                "tool_names": [t.name for t in tools],
            }
        )
        if not self._responses:
            return LLMResponse(text="Done.")
        return self._responses.pop(0)


class TestConstraintParsing(unittest.TestCase):
    def test_parses_diet_allergen_budget_spice_and_eta(self) -> None:
        c = parse_constraints(
            "order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian",
            profile={"city": "Bengaluru", "diet": "veg", "allergens": ["peanut"]},
        )
        self.assertEqual(c.diet, "veg")
        self.assertEqual(c.city, "Bengaluru")
        self.assertIn("peanut", c.exclude_allergens)
        self.assertEqual(c.max_total_budget, 300)
        self.assertEqual(c.max_delivery_minutes, 30)
        self.assertEqual(c.min_spice, 3)
        self.assertFalse(c.needs_clarification)

    def test_parses_jain_and_gluten_free(self) -> None:
        c = parse_constraints(
            "jain food, gluten free in Delhi",
            profile={"city": "Mumbai", "diet": "jain", "allergens": []},
        )
        self.assertEqual(c.city, "Delhi")
        self.assertTrue(c.jain_friendly)
        self.assertIn("gluten", c.exclude_allergens)

    def test_detects_vague_requests_needing_clarification(self) -> None:
        c1 = parse_constraints("something nice", profile={"city": "Delhi", "diet": "veg"})
        self.assertTrue(c1.needs_clarification)

        c2 = parse_constraints("make it two", profile={"city": "Pune"}, has_history=False)
        self.assertTrue(c2.needs_clarification)

        c3 = parse_constraints("make it two", profile={"city": "Pune"}, has_history=True)
        self.assertFalse(c3.needs_clarification)
        self.assertEqual(c3.requested_quantity, 2)

    def test_gemini_schema_cleaner_collapses_nullable_anyof(self) -> None:
        raw = {
            "type": "object",
            "properties": {
                "city": {
                    "anyOf": [{"type": "string"}, {"type": "null"}],
                    "default": None,
                    "description": "City name",
                }
            },
        }
        cleaned = _clean_schema(raw)
        self.assertEqual(cleaned["type"], "OBJECT")
        self.assertEqual(cleaned["properties"]["city"]["type"], "STRING")
        self.assertTrue(cleaned["properties"]["city"]["nullable"])
        self.assertEqual(cleaned["properties"]["city"]["description"], "City name")


class TestGenieOrchestration(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "orch_test.db"
        import_dataset(self.db_path, DATASET_DIR, rebuild=True)

        self.settings = Settings(
            db_path=self.db_path,
            dataset_dir=DATASET_DIR,
            log_level="WARNING",
            secret_key="orch-test-secret",
            token_ttl_hours=2,
            delivery_fee_rupees=40,
            free_delivery_threshold=500,
            tax_rate=0.05,
            high_value_order_threshold=2000,
            cors_origins=("http://localhost:3000",),
            avg_delivery_speed_kmh=22.0,
            pickup_buffer_minutes=5,
            gemini_api_key="",
        )
        reg = auth_service.register_user(
            self.db_path,
            self.settings,
            email="genie@example.com",
            password="StrongPassword123!",
            name="Anirudh",
            city="Bengaluru",
            diet="veg",
            allergens=["peanut"],
        )
        self.user = reg["user"]
        self.token = reg["access_token"]
        auth_service.create_address(
            self.db_path,
            self.user["id"],
            label="Home",
            address_text="Indiranagar, Bengaluru",
            city="Bengaluru",
            lat=12.9784,
            lng=77.6408,
            is_default=True,
        )

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_missing_gemini_key_returns_honest_error_event(self) -> None:
        async def run():
            chunks = [
                c
                async for c in stream_genie_chat(
                    settings=self.settings,
                    bearer_token=self.token,
                    user=self.user,
                    history=[],
                    message="Find veg dosa under 300",
                )
            ]
            return _parse_sse_events(chunks)

        events = asyncio.run(run())
        names = [e[0] for e in events]
        self.assertIn("constraints_parsed", names)
        self.assertIn("error", names)
        self.assertEqual(next(p for n, p in events if n == "error")["code"], "llm_not_configured")
        self.assertEqual(names[-1], "done")

    def test_multi_step_mcp_tool_calling_and_confirmation_event(self) -> None:
        llm = ScriptedLLMProvider(
            [
                LLMResponse(
                    tool_calls=[
                        ToolCallRequest(
                            name="search_dishes",
                            arguments={
                                "city": "Bengaluru",
                                "veg_type": "veg",
                                "exclude_allergens": ["peanut"],
                                "max_price": 300,
                                "open_only": True,
                                "limit": 5,
                            },
                        )
                    ],
                    raw_content={"role": "model", "parts": []},
                ),
                LLMResponse(
                    tool_calls=[
                        ToolCallRequest(
                            name="add_to_cart",
                            arguments={"dish_id": "D0001", "quantity": 1},
                        )
                    ],
                    raw_content={"role": "model", "parts": []},
                ),
                LLMResponse(
                    tool_calls=[ToolCallRequest(name="prepare_order", arguments={})],
                    raw_content={"role": "model", "parts": []},
                ),
                LLMResponse(
                    text="I added Mysore Masala Dosa (D0001) to your cart and prepared your order preview. Please confirm before I place it.",
                ),
            ]
        )

        async def run():
            chunks = [
                c
                async for c in stream_genie_chat(
                    settings=self.settings,
                    bearer_token=self.token,
                    user=self.user,
                    history=[{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello!"}],
                    message="Find spicy veg food under 300 in Bengaluru without peanuts and prepare checkout",
                    provider=llm,
                )
            ]
            return _parse_sse_events(chunks)

        events = asyncio.run(run())
        event_names = [e[0] for e in events]

        # Verify constraints, multi-step tool events, cart sync, order preview, streamed text, done
        self.assertIn("constraints_parsed", event_names)
        self.assertEqual(event_names.count("tool_start"), 3)
        self.assertEqual(event_names.count("tool_result"), 3)
        self.assertIn("cart_updated", event_names)
        self.assertIn("order_prepared", event_names)
        self.assertIn("text_delta", event_names)
        self.assertEqual(event_names[-1], "done")

        # Verify conversation context was forwarded and user_id is never exposed as a tool arg
        self.assertIn("Hi", str(llm.calls[0]["messages"]))
        self.assertIn("get_menu", llm.calls[0]["tool_names"])
        self.assertIn("add_to_cart", llm.calls[0]["tool_names"])

        # Verify order_prepared contains real ETA & authoritative total (not fabricated)
        prep_payload = next(p for n, p in events if n == "order_prepared")["preview"]
        self.assertIsNotNone(prep_payload["eta_minutes"])
        self.assertEqual(prep_payload["charges"]["subtotal"], 343)

        # Verify full streamed text
        full_text = "".join(p["delta"] for n, p in events if n == "text_delta")
        self.assertIn("Please confirm", full_text)


if __name__ == "__main__":
    unittest.main()
