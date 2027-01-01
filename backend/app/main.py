"""FastAPI application factory serving REST API and compiled React SPA."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app import __version__
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.database.session import SessionLocal
from app.database.seed import seed_defaults


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Apply baseline local-first security headers to every HTTP response."""

    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy",
            "microphone=(self), camera=(), geolocation=()",
        )
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; "
            "media-src 'self' blob:; "
            "font-src 'self' data:; "
            "connect-src 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self';",
        )
        return response


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.resolved_database_path.parent.mkdir(parents=True, exist_ok=True)
    settings.resolved_backup_dir.mkdir(parents=True, exist_ok=True)

    # Seed defaults only if schema is already migrated (avoids failing before Alembic runs).
    from sqlalchemy import inspect
    from app.database.session import engine

    if inspect(engine).has_table("categories") and inspect(engine).has_table("app_settings"):
        with SessionLocal() as db:
            seed_defaults(db)

    yield


def _mount_spa(app: FastAPI, dist_dir: Path) -> None:
    """Serve built Vite assets and SPA fallback without ever exposing data/ or backups/."""
    assets_dir = dist_dir / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="spa-assets")

    dist_resolved = dist_dir.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        normalized = full_path.lstrip("/").lower()
        if (
            normalized.startswith("api/")
            or normalized in {"data", "backups", ".env", "backend"}
            or normalized.startswith(("data/", "backups/", "backend/", ".env."))
        ):
            return JSONResponse(
                status_code=404,
                content={"error": {"code": "not_found", "message": "Resource not found"}},
            )

        if not dist_resolved.is_dir():
            return JSONResponse(
                status_code=200,
                content={
                    "app": "MyMoney",
                    "version": __version__,
                    "message": "Backend is running. Build frontend (npm run build) to serve the web app.",
                },
            )

        if full_path:
            candidate = (dist_resolved / full_path).resolve()
            if (
                candidate.is_relative_to(dist_resolved)
                and candidate.is_file()
            ):
                return FileResponse(str(candidate))

        index_file = dist_resolved / "index.html"
        if index_file.is_file():
            return FileResponse(str(index_file))

        return JSONResponse(
            status_code=404,
            content={"error": {"code": "not_found", "message": "Frontend build not found"}},
        )


def create_app() -> FastAPI:
    """Create and configure the MyMoney FastAPI application instance."""
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        docs_url="/docs" if settings.is_debug else None,
        redoc_url="/redoc" if settings.is_debug else None,
        openapi_url="/openapi.json" if settings.is_debug else None,
        lifespan=lifespan,
    )

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Idempotency-Key"],
    )

    register_exception_handlers(app)
    app.include_router(api_router)
    _mount_spa(app, settings.resolved_frontend_dist)

    return app


app = create_app()
