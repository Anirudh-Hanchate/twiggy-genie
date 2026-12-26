"""FastAPI dependencies for settings and authenticated user resolution."""

from __future__ import annotations

from typing import Any

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings
from app.core.errors import UnauthorizedError
from app.services.auth_service import authenticate_bearer_token

bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Authentication required. Provide a Bearer token.")
    return authenticate_bearer_token(settings.db_path, settings, credentials.credentials)
