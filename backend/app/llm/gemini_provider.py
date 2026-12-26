"""Gemini REST API adapter implementing the provider-agnostic LLMProvider interface."""

from __future__ import annotations

import logging
from typing import Any

import httpx2

from app.core.errors import AppError
from app.llm.base import LLMProvider, LLMResponse, ToolCallRequest, ToolSpec

logger = logging.getLogger(__name__)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


def _clean_schema(schema: Any) -> Any:
    """Convert JSON Schema from MCP tools into Gemini-compatible function parameter schema."""
    if not isinstance(schema, dict):
        return schema

    # Collapse Pydantic v2 anyOf: [T, {"type": "null"}] into nullable T
    if "anyOf" in schema and isinstance(schema["anyOf"], list):
        non_null = [s for s in schema["anyOf"] if isinstance(s, dict) and s.get("type") != "null"]
        has_null = any(isinstance(s, dict) and s.get("type") == "null" for s in schema["anyOf"])
        if len(non_null) == 1:
            merged = _clean_schema(non_null[0])
            if isinstance(merged, dict):
                if "description" in schema and "description" not in merged:
                    merged["description"] = schema["description"]
                if "default" in schema and schema["default"] is not None:
                    merged.setdefault("default", schema["default"])
                if has_null:
                    merged["nullable"] = True
                return merged

    out: dict[str, Any] = {}
    for key, val in schema.items():
        if key in ("title", "$defs", "additionalProperties", "default"):
            continue
        if key == "type" and isinstance(val, str):
            out["type"] = val.upper()
        elif key == "properties" and isinstance(val, dict):
            out["properties"] = {pk: _clean_schema(pv) for pk, pv in val.items()}
        elif key == "items":
            out["items"] = _clean_schema(val)
        elif key in ("description", "enum", "required", "nullable", "minimum", "maximum"):
            out[key] = val
    if "type" not in out and "properties" in out:
        out["type"] = "OBJECT"
    return out


class GeminiProvider(LLMProvider):
    def __init__(self, api_key: str, model: str = "gemini-3.5-flash-lite") -> None:
        self.api_key = api_key
        self.model = model

    @property
    def provider_name(self) -> str:
        return f"gemini:{self.model}"

    async def generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec],
    ) -> LLMResponse:
        if not self.api_key:
            raise AppError(
                "GEMINI_API_KEY is not configured. Set GEMINI_API_KEY in the backend environment to enable Genie AI chat.",
                code="llm_not_configured",
            )

        contents: list[dict[str, Any]] = []
        for msg in messages:
            role = msg["role"]
            if role == "model_raw":
                contents.append(msg["raw_content"])
            elif role == "tool_results":
                parts = [
                    {
                        "functionResponse": {
                            "name": tr["name"],
                            "response": tr["result"] if isinstance(tr["result"], dict) else {"value": tr["result"]},
                        }
                    }
                    for tr in msg["results"]
                ]
                contents.append({"role": "user", "parts": parts})
            elif role == "assistant":
                contents.append({"role": "model", "parts": [{"text": msg["content"]}]})
            else:
                contents.append({"role": "user", "parts": [{"text": msg["content"]}]})

        payload: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.2},
        }
        if tools:
            payload["tools"] = [
                {
                    "function_declarations": [
                        {
                            "name": t.name,
                            "description": t.description,
                            "parameters": _clean_schema(t.parameters),
                        }
                        for t in tools
                    ]
                }
            ]

        url = f"{GEMINI_API_BASE}/{self.model}:generateContent"
        try:
            async with httpx2.AsyncClient(timeout=60.0) as client:
                resp = await client.post(
                    url,
                    headers={"x-goog-api-key": self.api_key},
                    json=payload,
                )
        except Exception as exc:
            logger.exception("Gemini request failed")
            raise AppError(f"Failed to contact Gemini API: {exc}", code="llm_request_failed") from exc

        if resp.status_code >= 400:
            logger.error("Gemini API error %s: %s", resp.status_code, resp.text[:500])
            detail_msg = ""
            try:
                err_json = resp.json()
                detail_msg = err_json.get("error", {}).get("message", "")
            except Exception:
                detail_msg = resp.text[:200]
            raise AppError(
                f"Gemini API returned HTTP {resp.status_code}: {detail_msg or 'Check GEMINI_API_KEY and GEMINI_MODEL.'}",
                code="llm_api_error",
                details=detail_msg[:300],
            )

        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise AppError("Gemini returned no candidates.", code="llm_empty_response")

        content = candidates[0].get("content") or {}
        parts = content.get("parts") or []

        text_chunks: list[str] = []
        tool_calls: list[ToolCallRequest] = []
        for idx, part in enumerate(parts):
            if "text" in part and part["text"]:
                text_chunks.append(part["text"])
            elif "functionCall" in part:
                fc = part["functionCall"]
                tool_calls.append(
                    ToolCallRequest(
                        name=fc.get("name", ""),
                        arguments=fc.get("args") or {},
                        call_id=f"call_{idx}_{fc.get('name', '')}",
                    )
                )

        return LLMResponse(
            text="".join(text_chunks),
            tool_calls=tool_calls,
            raw_content=content,
        )
