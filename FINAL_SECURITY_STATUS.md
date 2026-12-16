# ROGERS — Final Security Status

**Assessment Date:** 2026-12-09
**Security Posture:** **Verified for Controlled Single-Worker HTTPS Deployment** (0 Critical, 0 High issues).

## Verified Controls
- **Authentication:** Google OIDC ID token signature, `iss`, `aud`, `exp`, `email_verified`, and `sub` verified on backend (`backend/app/routes/auth.py`).
- **Sessions & CSRF:** Server-side SHA-256 session & CSRF token hashes, `HttpOnly` + `SameSite=Lax` cookies, `Secure` enforced in production, `hmac.compare_digest` CSRF verification.
- **Encryption:** AES-256-GCM envelope encryption (`backend/app/security/vault.py`) with per-user DEKs, fresh 96-bit `os.urandom(12)` nonces, AAD cross-user binding, and Windows DPAPI Master Key sealing.
- **Isolation:** Router-level `enforce_project_isolation`, per-user `generated_projects/users/<uid>/` and `dist_packages/users/<uid>/` directories, `.resolve().is_relative_to(...)` and symlink checks.
- **Production Guards:** `validate_security_startup_config()` and `get_cors_origins()` in `backend/app/main.py` enforce `ROGERS_REQUIRE_AUTH=true`, `ROGERS_GOOGLE_CLIENT_ID`, `ROGERS_COOKIE_SECURE=true`, and HTTPS-only non-localhost `ROGERS_CORS_ORIGINS` when `ROGERS_ENV=production`.
- **Rate Limiting:** Bounded `SlidingWindowRateLimiter` (`max_buckets=5000`) with explicit `ROGERS_TRUSTED_PROXIES`.

## Scanner Summary
| Tool | Result | Notes |
|------|--------|-------|
| `pytest` (security & isolation suites) | **72/72 PASS** | Includes all Phase 6 & Phase 8 regression tests |
| `bandit -r backend/app -ll` | **0 High, 1 Medium (FP)** | `B104` at `main.py:61` is a denylist blocking `"0.0.0.0"` in CORS |
| `ruff --select S,E9,F63,F7,F82` | **1 S104 (FP)** | Same `"0.0.0.0"` CORS denylist at `main.py:61`; 0 issues in `security/` & routes |
| `pip-audit` | **0 App CVEs** | `certifi 2026.7.22` and `pip 26.0.1` updates available |
| `Semgrep` / `Gitleaks` | **Not Installed** | Unavailable locally; recommended in CI |
