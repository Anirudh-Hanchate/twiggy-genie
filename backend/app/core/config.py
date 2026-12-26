"""Environment-driven configuration for Twiggy Genie backend."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Repo root is three levels up from backend/app/core/config.py
REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DB_PATH = REPO_ROOT / "backend" / "data" / "twiggy.db"
DEFAULT_DATASET_DIR = REPO_ROOT / "dataset"

# Load .env files automatically for local development (explicit env vars take precedence).
load_dotenv(REPO_ROOT / ".env", override=False)
load_dotenv(REPO_ROOT / "backend" / ".env", override=False)


@dataclass(frozen=True)
class Settings:
    db_path: Path
    dataset_dir: Path
    log_level: str
    secret_key: str
    token_ttl_hours: int
    delivery_fee_rupees: int
    free_delivery_threshold: int
    tax_rate: float
    high_value_order_threshold: int
    cors_origins: tuple[str, ...]
    avg_delivery_speed_kmh: float
    pickup_buffer_minutes: int
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    mcp_server_url: str = ""


def get_settings() -> Settings:
    """Load settings from environment variables with safe local defaults."""
    db_path = Path(os.getenv("TWIGGY_DB_PATH", str(DEFAULT_DB_PATH))).expanduser()
    if not db_path.is_absolute():
        db_path = (REPO_ROOT / db_path).resolve()

    dataset_dir = Path(os.getenv("TWIGGY_DATASET_DIR", str(DEFAULT_DATASET_DIR))).expanduser()
    if not dataset_dir.is_absolute():
        dataset_dir = (REPO_ROOT / dataset_dir).resolve()

    cors_raw = os.getenv("TWIGGY_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    cors_origins = tuple(origin.strip() for origin in cors_raw.split(",") if origin.strip())

    return Settings(
        db_path=db_path,
        dataset_dir=dataset_dir,
        log_level=os.getenv("TWIGGY_LOG_LEVEL", "INFO").upper(),
        secret_key=os.getenv("TWIGGY_SECRET_KEY", "dev-insecure-change-me-in-production"),
        token_ttl_hours=int(os.getenv("TWIGGY_TOKEN_TTL_HOURS", "24")),
        delivery_fee_rupees=int(os.getenv("TWIGGY_DELIVERY_FEE_RUPEES", "40")),
        free_delivery_threshold=int(os.getenv("TWIGGY_FREE_DELIVERY_THRESHOLD", "500")),
        tax_rate=float(os.getenv("TWIGGY_TAX_RATE", "0.05")),
        high_value_order_threshold=int(os.getenv("TWIGGY_HIGH_VALUE_THRESHOLD", "2000")),
        cors_origins=cors_origins,
        avg_delivery_speed_kmh=float(os.getenv("TWIGGY_AVG_SPEED_KMH", "22.0")),
        pickup_buffer_minutes=int(os.getenv("TWIGGY_PICKUP_BUFFER_MINUTES", "5")),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
        mcp_server_url=os.getenv("TWIGGY_MCP_SERVER_URL", "").strip(),
    )
