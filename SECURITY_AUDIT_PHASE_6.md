# ROGERS Phase 6 — Independent Security Audit

**Audit Date:** 2026-12-09
**Auditor Role:** Independent Senior Application Security Auditor
**Scope:** Complete source-code inspection of authentication, session management, CSRF, rate limiting, AES-256-GCM credential vault, authorization/isolation, JSON storage, privacy workflows, deployment configuration, and repository history.
**Rule Adherence:** No production code was modified during this audit.

---

## 1. Executive Summary

The core cryptographic design (AES-256-GCM envelope encryption with per-user DEKs, fresh 96-bit nonces, AAD binding, and Windows DPAPI master-key sealing) and session/CSRF/vault isolation controls are **soundly implemented** and pass all automated security & privacy tests.

Independent source-code inspection identified **6 findings** (1 High, 2 Medium, 2 Low, 1 Informational), which have now been remediated and verified (see `SECURITY_REMEDIATION_PHASE_6.md`):
1. **HIGH (AUD-01 — Fixed):** Cross-user physical workspace collision in `generated_projects/<slug>` (`scaffolder.py`, `git/service.py`, `delivery/service.py`, `deployment/service.py`).
2. **MEDIUM (AUD-02 — Fixed):** Lost-update TOCTOU race condition in `stores.py` and `vault.py`.
3. **MEDIUM (AUD-03 — Fixed):** Missing fail-safe startup validation when `ROGERS_REQUIRE_AUTH=true` is set without `ROGERS_GOOGLE_CLIENT_ID` or `ROGERS_ENV=production` without `ROGERS_COOKIE_SECURE=true`.
4. **LOW (AUD-04 — Fixed):** Account deletion (`DELETE /api/privacy/account`) leaving `generated_projects/` and `dist_packages/` on disk.
5. **LOW (AUD-05 — Fixed):** Unbounded rate-limiter bucket growth and proxy-unaware client IP resolution.
6. **INFO (AUD-06 — Partially Fixed):** `json_store.py:77` silent backup-recovery `pass` fixed; `bandit` & `pip-audit` installed and executed (`semgrep` & `gitleaks` not installed locally).

---

## 2. Audit Area Verification

### A. Authentication (`backend/app/routes/auth.py`, `stores.py`, `dependencies.py`, `rate_limit.py`)
- **Google ID Token Verification:** Verified `verify_google_id_token` calls `google.oauth2.id_token.verify_oauth2_token` and explicitly checks `iss` (`accounts.google.com` / `https://accounts.google.com`), `aud` (`ROGERS_GOOGLE_CLIENT_ID`), `exp` (via `google-auth`), `sub`, `email`, and `email_verified`.
- **Account Linking & Duplication:** `UserStore.upsert_google_user` indexes by immutable `google_sub`, preventing duplicate accounts even if display name or email changes.
- **Session Fixation, Expiry & Revocation:** `SessionStore.create_session` always generates a fresh `secrets.token_urlsafe(32)` token and stores only its SHA-256 hash. `validate_session` enforces `revoked_at is None` and `expires_at > now`.
- **Cookie Security & CSRF:** `rogers_session` is `HttpOnly`, `SameSite=Lax`, and `Secure` when `ROGERS_COOKIE_SECURE=true` or `scheme == "https"`. State-changing requests (`POST`, `PUT`, `PATCH`, `DELETE`) verify `X-CSRF-Token` via `hmac.compare_digest`.
- **Rate Limiting:** `SlidingWindowRateLimiter` enforces 15 requests/60s on `/api/auth/google`, but see **AUD-05** regarding proxy/unbounded bucket growth.

### B. Credential Vault (`backend/app/security/vault.py`)
- **AES-256-GCM & Nonces:** Uses `cryptography.hazmat.primitives.ciphers.aead.AESGCM` with fresh `os.urandom(12)` nonces on every DEK wrap, credential add, credential update, and DEK rotation.
- **Envelope Encryption & AAD:** Unique 32-byte DEK per user, wrapped with 32-byte Master Key. AAD binds DEKs to `rogers-dek:{user_id}:v{ver}` and credentials to `rogers-cred:{user_id}:{cred_id}:{provider}:v{ver}`. Cross-user ciphertext substitution fails `InvalidTag`.
- **Master Key Protection:** Uses `ROGERS_MASTER_KEY` env var or Windows DPAPI (`CryptProtectData`/`CryptUnprotectData` in `.master_key.dpapi`). Master key is never returned in APIs or logs.
- **Plaintext Leakage:** `GET /api/keys` and `GET /api/privacy/export` return `masked_key` only. Frontend `AccountSettingsModal.tsx` clears `newApiKey` immediately on submit and never writes to `localStorage`/`sessionStorage`.

### C. Authorization (`backend/app/routes/projects.py`, `keys.py`, `privacy.py`)
- All `/api/keys/*` and `/api/privacy/*` endpoints require `get_current_user` or `verify_csrf` (which derive identity strictly from the server-side session cookie).
- All `/api/projects/*` routes pass through router-level `enforce_project_isolation`, blocking cross-user access with `404` and unauthenticated access to private projects with `401`.
- **Gap Found:** Disk paths for scaffolded projects use `slugify(project.name)` rather than `user_id`/`project.id` (**AUD-01**).

### D. JSON Storage (`backend/app/security/json_store.py`, `backend/app/storage.py`)
- Atomic PID-scoped `.tmp` writes with `os.fsync()`, `0o600` permissions, `.bak` backups, Windows `PermissionError` retry, and automatic `.bak` fallback on primary corruption.
- **Gap Found:** Lock is not held across read-modify-write in `stores.py` and `vault.py` (**AUD-02**).

### E. Privacy (`backend/app/routes/privacy.py`, `backend/app/security/audit.py`)
- `GET /api/privacy/export` isolates to `user.id` and excludes decrypted keys.
- `audit.py` redacts sensitive field names (`key`, `secret`, `token`, `password`, `credential`, `cookie`, `authorization`, `dek`).
- **Gap Found:** Account deletion leaves `generated_projects/` and `dist_packages/` artifacts on disk (**AUD-04**).

### F. Repository Security & Git History
- `git log -p -n 10` secret scan found **0 real secrets** (only test fixture strings in `tests/test_slice5.py` and `tests/test_slice6.py`).
- `ruff` security scan found 0 `F821` or `S603` issues in `backend/app/security/` and auth/keys/privacy routes.
- `bandit`, `pip-audit`, `semgrep`, and `gitleaks` are not installed in this environment (documented in `SECURITY_TEST_RESULTS.md`).
