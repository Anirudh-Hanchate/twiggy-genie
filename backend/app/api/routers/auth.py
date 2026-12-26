"""Authentication, user profile, MCP token, and saved address routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status

from app.api.deps import get_app_settings, get_current_user
from app.core.config import Settings
from app.schemas.auth import (
    AddressCreateRequest,
    AddressResponse,
    AuthResponse,
    CreatedTokenResponse,
    CreateTokenRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    TokenInfoResponse,
    UserProfileResponse,
)
from app.services import auth_service

router = APIRouter(prefix="/api/v1", tags=["Auth & Profile"])


@router.post("/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, settings: Settings = Depends(get_app_settings)):
    return auth_service.register_user(
        settings.db_path,
        settings,
        email=payload.email,
        password=payload.password,
        name=payload.name,
        city=payload.city,
        diet=payload.diet,
        allergens=payload.allergens,
        budget=payload.budget,
    )


@router.post("/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, settings: Settings = Depends(get_app_settings)):
    return auth_service.login_user(
        settings.db_path,
        settings,
        email=payload.email,
        password=payload.password,
    )


@router.get("/auth/me", response_model=UserProfileResponse)
def me(current_user: dict[str, Any] = Depends(get_current_user)):
    return current_user


@router.patch("/auth/profile", response_model=UserProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    return auth_service.update_user_profile(
        settings.db_path,
        current_user["id"],
        name=payload.name,
        city=payload.city,
        diet=payload.diet,
        allergens=payload.allergens,
        budget=payload.budget,
        fields_set=payload.model_fields_set,
    )


@router.post(
    "/auth/tokens",
    response_model=CreatedTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Issue a revocable personal token for MCP or API clients",
)
def create_token(
    payload: CreateTokenRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    return auth_service.create_personal_token(
        settings.db_path,
        current_user["id"],
        label=payload.label,
        expires_in_days=payload.expires_in_days,
    )


@router.get("/auth/tokens", response_model=list[TokenInfoResponse])
def list_tokens(
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    return auth_service.list_personal_tokens(settings.db_path, current_user["id"])


@router.delete("/auth/tokens/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_token(
    token_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    auth_service.revoke_personal_token(settings.db_path, current_user["id"], token_id)


@router.get("/addresses", response_model=list[AddressResponse])
def list_addresses(
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    return auth_service.list_addresses(settings.db_path, current_user["id"])


@router.post("/addresses", response_model=AddressResponse, status_code=status.HTTP_201_CREATED)
def create_address(
    payload: AddressCreateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    return auth_service.create_address(
        settings.db_path,
        current_user["id"],
        label=payload.label,
        address_text=payload.address_text,
        city=payload.city,
        lat=payload.lat,
        lng=payload.lng,
        is_default=payload.is_default,
    )


@router.delete("/addresses/{address_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_address(
    address_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
):
    auth_service.delete_address(settings.db_path, current_user["id"], address_id)
