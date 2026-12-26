"""Authentication, user profile, address, and personal token schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

DietType = Literal["veg", "jain", "egg", "nonveg"]


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=8, max_length=128)
    name: str = Field(..., min_length=1, max_length=120)
    city: str | None = Field(default=None, max_length=80)
    diet: DietType | None = None
    allergens: list[str] = Field(default_factory=list)
    budget: int | None = Field(default=None, ge=0)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    city: str | None = Field(default=None, max_length=80)
    diet: DietType | None = None
    allergens: list[str] | None = None
    budget: int | None = Field(default=None, ge=0)


class UserProfileResponse(BaseModel):
    id: str
    email: str
    name: str
    city: str | None
    diet: DietType | None
    allergens: list[str]
    budget: int | None
    created_at: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserProfileResponse


class CreateTokenRequest(BaseModel):
    label: str = Field(..., min_length=1, max_length=80)
    expires_in_days: int | None = Field(default=30, ge=1, le=365)


class CreatedTokenResponse(BaseModel):
    id: str
    label: str
    token: str = Field(description="Shown only once; store securely.")
    expires_at: str | None
    created_at: str


class TokenInfoResponse(BaseModel):
    id: str
    label: str
    expires_at: str | None
    revoked_at: str | None
    created_at: str


class AddressCreateRequest(BaseModel):
    label: str = Field(..., min_length=1, max_length=60)
    address_text: str = Field(..., min_length=3, max_length=300)
    city: str = Field(..., min_length=2, max_length=80)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    is_default: bool = False


class AddressResponse(BaseModel):
    id: str
    label: str
    address_text: str
    city: str
    lat: float | None
    lng: float | None
    is_default: bool
    created_at: str
