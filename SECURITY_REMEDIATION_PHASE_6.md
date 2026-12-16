# ROGERS Phase 6 — Security Remediation Report

**Remediation Date:** 2026-12-09
**Test Evidence:** `69 passed, 0 failed` (`pytest`), `tsc && vite build` passed (0 errors), `bandit -ll` (0 High/Medium), `ruff` security scan on security modules (`All checks passed!`).

---

## Finding Status Summary

| ID | Severity | Title | Status | Verification Evidence |
|----|----------|-------|--------|-----------------------|
| **AUD-01** | High | Cross-user physical workspace collision in `generated_projects/` & `dist_packages/` | **Fixed** | `test_aud01_cross_user_project_workspace_isolation` |
| **AUD-02** | Medium | Lost-update TOCTOU race condition in JSON stores & vault | **Fixed** | `test_aud02_concurrent_vault_writes_atomic` |
| **AUD-03** | Medium | Missing fail-safe startup validation for `ROGERS_REQUIRE_AUTH` / `ROGERS_ENV=production` | **Fixed** | `test_aud03_startup_validation_fail_safe` |
| **AUD-04** | Low | Incomplete artifact cleanup on account deletion | **Fixed** | `test_aud04_account_deletion_cleans_owned_artifacts` |
| **AUD-05** | Low | Unbounded rate-limiter buckets & proxy-unaware IP resolution | **Fixed** | `test_aud05_rate_limiter_bounded_and_proxy_aware` |
| **AUD-06** | Info | Silent `except Exception: pass` in `json_store.py` & missing scanners | **Partially Fixed** | `json_store.py` logged + `ruff` clean; **Bandit** & **pip-audit** installed and run; **Semgrep** & **Gitleaks** not installed locally |

---

## Detailed Remediation Log

1. **AUD-01 (`scaffolder.py`, `git/service.py`, `implementation/service.py`, `delivery/service.py`, `deployment/service.py`, `routes/projects.py`):**
   - Added `resolve_project_dir(project)` isolating user-owned projects under `generated_projects/users/<owner_user_id>/<slug>-<project_id>` with ID validation, `is_relative_to` containment, and symlink rejection.
   - Isolated user-owned delivery zip packages under `dist_packages/users/<owner_user_id>/`.
2. **AUD-02 (`stores.py`, `vault.py`, `storage.py`):**
   - Held `get_file_lock(path)` / `_STORAGE_LOCK` across the entire read-modify-write transaction for all user, session, preference, vault, and project mutations.
3. **AUD-03 (`main.py`):**
   - Added `validate_security_startup_config()` in FastAPI `lifespan` to fail fast if `ROGERS_REQUIRE_AUTH=true` lacks `ROGERS_GOOGLE_CLIENT_ID` or if `ROGERS_ENV=production` lacks `ROGERS_COOKIE_SECURE=true`, while keeping local development (`ROGERS_REQUIRE_AUTH=false`) unaffected.
4. **AUD-04 (`routes/privacy.py`):**
   - Updated `DELETE /api/privacy/account` to safely delete only the authenticated user's isolated `generated_projects/users/<uid>` workspace and `dist_packages/users/<uid>` packages, leaving other users' files untouched.
5. **AUD-05 (`security/rate_limit.py`):**
   - Bounded `SlidingWindowRateLimiter` with `OrderedDict`, `max_buckets=5000`, and expired-bucket pruning. Added `resolve_client_ip` honoring `X-Forwarded-For` only when `request.client.host` is in `ROGERS_TRUSTED_PROXIES`.
6. **AUD-06 (`security/json_store.py`, scanner runs):**
   - Logged backup recovery failures via `logger.warning(...)`. Installed and executed `bandit` and `pip-audit`.
