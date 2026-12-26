"""FastAPI application entrypoint for the Twiggy Commerce API."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routers import auth, cart, catalog, chat, orders
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.migrator import run_migrations

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    active_settings = settings or get_settings()

    logging.basicConfig(
        level=getattr(logging, active_settings.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        applied = run_migrations(active_settings.db_path)
        if applied:
            logger.info("Applied pending migrations on startup: %s", applied)
        yield

    app = FastAPI(
        title="Twiggy Commerce API",
        version="1.0.0",
        description=(
            "Authoritative food ordering backend for Twiggy Genie. "
            "Enforces per-user authentication and authorization, conservative allergen handling, "
            "closed-restaurant blocking, coordinate-based delivery ETA, and explicit order confirmation."
        ),
        lifespan=lifespan,
    )
    app.state.settings = active_settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(active_settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.error_code,
                    "message": exc.message,
                    "details": exc.details,
                }
            },
        )

    @app.get("/health", tags=["System"])
    def health():
        return {"status": "ok", "service": "twiggy-commerce-api"}

    app.include_router(auth.router)
    app.include_router(catalog.router)
    app.include_router(cart.router)
    app.include_router(orders.router)
    app.include_router(chat.router)

    return app


app = create_app()
