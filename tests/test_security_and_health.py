import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.main import app


@pytest.mark.asyncio
async def test_health_endpoint_returns_ok_json():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.get("/health")
        assert res.status_code == 200
        assert res.json() == {"status": "OK"}
        assert res.headers.get("x-content-type-options") == "nosniff"
        assert res.headers.get("x-frame-options") == "DENY"


@pytest.mark.asyncio
async def test_api_health_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.get("/api/health")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "healthy"
        assert "active_provider" in data


@pytest.mark.asyncio
async def test_cors_restricts_untrusted_origin():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res_evil = await ac.options(
            "/api/projects",
            headers={
                "Origin": "https://evil.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert res_evil.headers.get("access-control-allow-origin") != "https://evil.example.com"

        res_local = await ac.options(
            "/api/projects",
            headers={
                "Origin": "http://localhost:5174",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert res_local.headers.get("access-control-allow-origin") == "http://localhost:5174"


@pytest.mark.asyncio
async def test_spa_serves_html_and_blocks_api_fallback():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res_root = await ac.get("/")
        assert res_root.status_code == 200
        assert "text/html" in res_root.headers.get("content-type", "")

        res_api_missing = await ac.get("/api/nonexistent-endpoint")
        assert res_api_missing.status_code == 404


@pytest.mark.asyncio
async def test_prod01_cors_preflight_allows_csrf_header():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.options(
            "/api/keys",
            headers={
                "Origin": "http://localhost:5174",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type, x-csrf-token",
            },
        )
        assert res.status_code == 200
        assert res.headers.get("access-control-allow-origin") == "http://localhost:5174"
        assert res.headers.get("access-control-allow-credentials") == "true"
        allowed_headers = (res.headers.get("access-control-allow-headers") or "").lower()
        assert "x-csrf-token" in allowed_headers


def test_prod02_production_startup_enforces_auth_and_tls(monkeypatch: pytest.MonkeyPatch):
    from backend.app.main import validate_security_startup_config

    monkeypatch.setenv("ROGERS_ENV", "production")
    monkeypatch.setenv("ROGERS_REQUIRE_AUTH", "false")
    monkeypatch.setenv("ROGERS_GOOGLE_CLIENT_ID", "cid.apps.googleusercontent.com")
    monkeypatch.setenv("ROGERS_COOKIE_SECURE", "true")
    monkeypatch.setenv("ROGERS_CORS_ORIGINS", "https://rogers.example.com")

    with pytest.raises(RuntimeError, match="ROGERS_REQUIRE_AUTH=true"):
        validate_security_startup_config()

    monkeypatch.setenv("ROGERS_REQUIRE_AUTH", "true")
    monkeypatch.delenv("ROGERS_GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("VITE_GOOGLE_CLIENT_ID", raising=False)
    with pytest.raises(RuntimeError, match="ROGERS_GOOGLE_CLIENT_ID"):
        validate_security_startup_config()

    monkeypatch.setenv("ROGERS_GOOGLE_CLIENT_ID", "cid.apps.googleusercontent.com")
    monkeypatch.setenv("ROGERS_COOKIE_SECURE", "false")
    with pytest.raises(RuntimeError, match="ROGERS_COOKIE_SECURE=true"):
        validate_security_startup_config()

    # Valid production configuration passes
    monkeypatch.setenv("ROGERS_COOKIE_SECURE", "true")
    validate_security_startup_config()

    # Local dev mode remains unaffected
    monkeypatch.setenv("ROGERS_ENV", "development")
    monkeypatch.setenv("ROGERS_REQUIRE_AUTH", "false")
    monkeypatch.setenv("ROGERS_COOKIE_SECURE", "false")
    monkeypatch.delenv("ROGERS_CORS_ORIGINS", raising=False)
    validate_security_startup_config()


@pytest.mark.asyncio
async def test_prod03_production_cors_excludes_localhost_and_validates_origins(
    monkeypatch: pytest.MonkeyPatch,
):
    from backend.app.main import create_app, get_cors_origins

    monkeypatch.setenv("ROGERS_ENV", "production")
    monkeypatch.setenv("ROGERS_CORS_ORIGINS", "https://rogers.example.com")

    origins = get_cors_origins()
    assert origins == ["https://rogers.example.com"]

    prod_app = create_app()
    transport = ASGITransport(app=prod_app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res_local = await ac.options(
            "/api/projects",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert res_local.headers.get("access-control-allow-origin") != "http://localhost:5173"

        res_prod = await ac.options(
            "/api/keys",
            headers={
                "Origin": "https://rogers.example.com",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "x-csrf-token",
            },
        )
        assert res_prod.status_code == 200
        assert res_prod.headers.get("access-control-allow-origin") == "https://rogers.example.com"
        assert "x-csrf-token" in (res_prod.headers.get("access-control-allow-headers") or "").lower()

    # Wildcard, malformed, HTTP, and localhost origins are rejected in production
    for bad_origin in (
        "*",
        "https://rogers.example.com/app",
        "ftp://rogers.example.com",
        "http://rogers.example.com",
        "https://localhost:5173",
        "https://127.0.0.1:8000",
    ):
        monkeypatch.setenv("ROGERS_CORS_ORIGINS", bad_origin)
        with pytest.raises(RuntimeError, match="Invalid"):
            get_cors_origins()
