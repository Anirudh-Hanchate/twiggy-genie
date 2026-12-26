"""Per-request Bearer token authentication middleware for the Twiggy MCP Server.

Supports both:
- Revocable personal MCP tokens (`twg_...`) issued via POST /api/v1/auth/tokens
- Signed HS256 access tokens issued via POST /api/v1/auth/login

User identity is ALWAYS derived from the verified token and stored in a
ContextVar for the lifetime of the request — never from AI tool arguments.
"""

from __future__ import annotations

import logging
from contextvars import ContextVar
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import Settings
from app.core.errors import UnauthorizedError
from app.services.auth_service import authenticate_bearer_token

logger = logging.getLogger(__name__)

_current_user_var: ContextVar[dict[str, Any] | None] = ContextVar(
    "twiggy_mcp_current_user", default=None
)


def get_authenticated_user() -> dict[str, Any]:
    """Return the authenticated user bound to the current MCP request."""
    user = _current_user_var.get()
    if user is None:
        raise UnauthorizedError(
            "Authentication required. Provide a valid Authorization: Bearer <token> header."
        )
    return user


class BearerAuthMiddleware(BaseHTTPMiddleware):
    """Starlette middleware that protects MCP endpoints while leaving /health public."""

    def __init__(self, app, *, settings: Settings, protected_prefix: str = "/mcp") -> None:
        super().__init__(app)
        self.settings = settings
        self.protected_prefix = protected_prefix

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        if not (path == self.protected_prefix or path.startswith(f"{self.protected_prefix}/")):
            return await call_next(request)

        auth_header = request.headers.get("authorization", "")
        if not auth_header.lower().startswith("bearer "):
            logger.warning("MCP auth rejected: missing bearer header (%s %s)", request.method, path)
            return JSONResponse(
                status_code=401,
                headers={"WWW-Authenticate": 'Bearer realm="twiggy-mcp"'},
                content={
                    "error": {
                        "code": "unauthorized",
                        "message": "Missing Authorization: Bearer <token> header.",
                    }
                },
            )

        raw_token = auth_header[7:].strip()
        try:
            user = authenticate_bearer_token(self.settings.db_path, self.settings, raw_token)
        except UnauthorizedError as exc:
            logger.warning("MCP auth rejected: %s (%s %s)", exc.message, request.method, path)
            return JSONResponse(
                status_code=401,
                headers={"WWW-Authenticate": 'Bearer realm="twiggy-mcp", error="invalid_token"'},
                content={
                    "error": {
                        "code": exc.error_code,
                        "message": exc.message,
                    }
                },
            )

        ctx_token = _current_user_var.set(user)
        try:
            return await call_next(request)
        finally:
            _current_user_var.reset(ctx_token)
