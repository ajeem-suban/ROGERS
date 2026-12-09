# ROGERS Security Architecture & Controls

**Last Updated:** 2026-12-09
**Cost Model:** 100% Free & Open-Source Software (no paid auth, encryption, KMS, or database subscriptions).

---

## 1. Authentication & Session Security
- **Google OpenID Connect (`POST /api/auth/google`):** Verifies Google ID tokens on the FastAPI backend using `google-auth` (`google.oauth2.id_token.verify_oauth2_token`) over `httpx`. Validates cryptographic signature, issuer (`accounts.google.com` / `https://accounts.google.com`), audience (`ROGERS_GOOGLE_CLIENT_ID`), expiration, verified email, and immutable `sub` claim.
- **Immutable Identity Key:** Accounts are keyed by internal UUID (`user_id`) and indexed by Google's immutable `sub`, never by mutable email addresses.
- **HTTP-Only Sessions:** Session tokens (`secrets.token_urlsafe(32)`) are stored server-side as SHA-256 hashes only in `data/security/sessions.json`. Cookies are `HttpOnly`, `SameSite=Lax`, and `Secure` when served over HTTPS or `ROGERS_COOKIE_SECURE=true`.
- **CSRF Protection:** State-changing requests (`POST`, `PUT`, `PATCH`, `DELETE`) on authenticated sessions require a matching `X-CSRF-Token` header verified via constant-time `hmac.compare_digest` against the session's SHA-256 CSRF hash.
- **Rate Limiting:** Sliding-window rate limiter (`15 requests / 60s` per client) on `/api/auth/google`.

---

## 2. Encrypted Per-User API Key Vault (`backend/app/security/vault.py`)
- **Isolated Per-User Vaults:** `data/security/vaults/<user_id>.vault.json`.
- **AES-256-GCM Envelope Encryption (`cryptography.hazmat.primitives.ciphers.aead.AESGCM`):**
  - **Master Key (KEK):** 32-byte key from `ROGERS_MASTER_KEY` (base64) or auto-generated and sealed via **Windows DPAPI (`CryptProtectData` / `CryptUnprotectData`)** in `data/security/.master_key.dpapi`.
  - **Per-User DEK:** 32-byte random key wrapped with the Master Key using a fresh 96-bit nonce and AAD = `rogers-dek:<user_id>:v<version>`.
  - **Credential Ciphertext:** Encrypted with the user's DEK using a fresh 96-bit nonce and AAD = `rogers-cred:<user_id>:<credential_id>:<provider>:v<version>`, preventing cross-user or cross-record ciphertext substitution.
- **Zero Plaintext Exposure:** API keys are never returned by GET endpoints (only masked values like `sk-1••••••••abcd`), never stored in `localStorage`/`sessionStorage`, and never written to `audit.log.jsonl` or exception messages.

---

## 3. Strict User-Data Isolation
- Central FastAPI dependencies (`get_current_user`, `verify_csrf`, `enforce_project_isolation`) derive user identity exclusively from the validated server-side session cookie.
- Cross-user access attempts to `/api/keys/*`, `/api/privacy/*`, or `/api/projects/{project_id}/*` are blocked with `401`/`404` without revealing existence of other users' resources, and logged as `project_access_denied` security events.

---

## 4. Security Headers, CORS & Production Startup Guards
- `get_cors_origins()` restricts production (`ROGERS_ENV=production`) to validated `ROGERS_CORS_ORIGINS` only (excluding `localhost`/`127.0.0.1` dev origins and rejecting wildcards). `allow_headers` permits `Content-Type`, `Authorization`, and `X-CSRF-Token`.
- `validate_security_startup_config()` fails fast if `ROGERS_ENV=production` lacks `ROGERS_REQUIRE_AUTH=true`, `ROGERS_GOOGLE_CLIENT_ID`, or `ROGERS_COOKIE_SECURE=true`.
- HTTP security headers middleware sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Permissions-Policy`.
- **Single-Worker Restriction:** While using local JSON persistence, production must run with `--workers 1`.
