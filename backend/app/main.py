import ipaddress
import logging
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse

from .routes.projects import router as projects_router
from .routes.health import router as health_router
from .routes.auth import router as auth_router
from .routes.keys import router as keys_router
from .routes.privacy import router as privacy_router
from .routes.ai_team import router as ai_team_router
from .routes.avengers import router as avengers_router
from .providers.factory import ProviderConfigurationError, get_ai_provider
from .ai.rate_limits import sanitize_provider_message

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("rogers")

_LOCAL_DEV_ORIGINS = [
    "http://localhost:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:5174",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]

_ORIGIN_RE = re.compile(r"^https?://[A-Za-z0-9.\-]+(:\d{1,5})?$")


def get_cors_origins() -> List[str]:
    """Builds and validates the CORS origin allowlist for the active environment."""
    env_mode = os.getenv("ROGERS_ENV", "development").lower().strip()
    raw_extra = os.getenv("ROGERS_CORS_ORIGINS", "")
    extra_origins: List[str] = []

    for item in raw_extra.split(","):
        origin = item.strip()
        if not origin:
            continue
        if origin == "*" or not _ORIGIN_RE.match(origin):
            raise RuntimeError(
                f"Invalid CORS origin '{origin}'. Origins must be explicit scheme://host[:port] values without wildcards or paths."
            )
        extra_origins.append(origin)

    if env_mode == "production":
        for origin in extra_origins:
            lower = origin.lower()
            if not lower.startswith("https://"):
                raise RuntimeError(
                    f"Invalid production CORS origin '{origin}': HTTPS is required in production."
                )
            host_part = lower.split("://", 1)[1].split(":", 1)[0]
            is_forbidden_host = host_part == "localhost"
            if not is_forbidden_host:
                try:
                    addr = ipaddress.ip_address(host_part.strip("[]"))
                    is_forbidden_host = addr.is_loopback or addr.is_unspecified
                except ValueError:
                    pass
            if is_forbidden_host:
                raise RuntimeError(
                    f"Invalid production CORS origin '{origin}': localhost/loopback origins are forbidden in production."
                )
        return extra_origins
    return _LOCAL_DEV_ORIGINS + extra_origins


def validate_security_startup_config() -> None:
    """Fails fast if auth, HTTPS cookies, or CORS are misconfigured for production."""
    require_auth = os.getenv("ROGERS_REQUIRE_AUTH", "false").lower() in ("true", "1", "yes")
    google_cid = (
        os.getenv("ROGERS_GOOGLE_CLIENT_ID", "").strip()
        or os.getenv("VITE_GOOGLE_CLIENT_ID", "").strip()
    )
    env_mode = os.getenv("ROGERS_ENV", "development").lower().strip()
    cookie_secure = os.getenv("ROGERS_COOKIE_SECURE", "").lower() in ("true", "1", "yes")

    if env_mode == "production":
        if not require_auth:
            raise RuntimeError(
                "Invalid configuration: ROGERS_ENV=production requires ROGERS_REQUIRE_AUTH=true."
            )
        if not google_cid:
            raise RuntimeError(
                "Invalid configuration: ROGERS_ENV=production requires ROGERS_GOOGLE_CLIENT_ID."
            )
        if not cookie_secure:
            raise RuntimeError(
                "Invalid configuration: ROGERS_ENV=production requires ROGERS_COOKIE_SECURE=true."
            )
    elif require_auth and not google_cid:
        raise RuntimeError(
            "Invalid configuration: ROGERS_REQUIRE_AUTH=true requires ROGERS_GOOGLE_CLIENT_ID."
        )

    # Validate CORS origin format at startup
    get_cors_origins()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    validate_security_startup_config()
    yield


def create_app() -> FastAPI:
    application = FastAPI(
        title="ROGERS — AI Project Orchestrator",
        description="Transforms software project ideas into structured, actionable engineering blueprints.",
        version="0.1.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=get_cors_origins(),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
    )

    @application.middleware("http")
    async def add_security_headers(request: Request, call_next):
        import uuid as _uuid
        request_id = request.headers.get("x-request-id") or _uuid.uuid4().hex[:12]
        response = await call_next(request)
        response.headers.setdefault("X-Request-ID", request_id)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        return response

    # Include API Routers
    @application.exception_handler(ProviderConfigurationError)
    async def handle_provider_configuration_error(_request: Request, exc: ProviderConfigurationError):
        return JSONResponse(
            status_code=503,
            content={"detail": sanitize_provider_message(str(exc))},
        )

    application.include_router(projects_router)
    application.include_router(health_router)
    application.include_router(auth_router)
    application.include_router(keys_router)
    application.include_router(privacy_router)
    application.include_router(ai_team_router)
    application.include_router(avengers_router)

    @application.get("/api/health")
    async def health_check():
        try:
            provider = get_ai_provider()
            return {
                "status": "healthy",
                "service": "ROGERS AI Project Orchestrator",
                "version": "0.1.0",
                "active_provider": provider.name,
            }
        except Exception as exc:
            return {
                "status": "degraded",
                "service": "ROGERS AI Project Orchestrator",
                "version": "0.1.0",
                "active_provider": None,
                "provider_error": str(exc),
            }

    # Serve built frontend if available
    frontend_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
    if frontend_dist.exists():
        application.mount("/assets", StaticFiles(directory=frontend_dist / "assets"), name="assets")

        @application.get("/{full_path:path}")
        async def serve_spa(full_path: str):
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not found")
            dist_root = frontend_dist.resolve()
            target_file = (frontend_dist / full_path).resolve()
            if not target_file.is_relative_to(dist_root):
                raise HTTPException(status_code=403, detail="Forbidden")
            if target_file.is_file():
                return FileResponse(target_file)
            return FileResponse(frontend_dist / "index.html")

    return application


app = create_app()
