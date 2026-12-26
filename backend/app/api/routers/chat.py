"""Streaming AI chat route backed by Gemini (swappable LLMProvider) and Twiggy MCP tools."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from app.api.deps import bearer_scheme, get_app_settings, get_current_user
from app.core.config import Settings
from app.core.errors import UnauthorizedError
from app.llm.agent import stream_genie_chat

router = APIRouter(prefix="/api/v1/chat", tags=["Genie AI Chat"])


class ChatMessageInput(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=6000)


class ChatStreamRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    history: list[ChatMessageInput] = Field(default_factory=list, max_length=30)


@router.post("/stream", summary="Stream Genie AI response with visible MCP tool execution events (SSE)")
async def chat_stream(
    payload: ChatStreamRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    if not credentials or not credentials.credentials:
        raise UnauthorizedError("Authentication required.")

    history_dicts = [{"role": m.role, "content": m.content} for m in payload.history]
    generator = stream_genie_chat(
        settings=settings,
        bearer_token=credentials.credentials,
        user=current_user,
        history=history_dicts,
        message=payload.message,
    )
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
