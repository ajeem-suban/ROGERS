# ROGERS — Deployment Security Checklist

Verify every item below before exposing ROGERS beyond `127.0.0.1` / local single-user development.

## 1. Authentication & Sessions
- [ ] `ROGERS_ENV=production` and `ROGERS_REQUIRE_AUTH=true` are set (startup will fail fast if `ROGERS_GOOGLE_CLIENT_ID` or `ROGERS_COOKIE_SECURE=true` is missing).
- [ ] If behind a reverse proxy, configure `ROGERS_TRUSTED_PROXIES` with the proxy's IP(s) so rate limiting uses `X-Forwarded-For` safely.
- [ ] `ROGERS_GOOGLE_CLIENT_ID` and `VITE_GOOGLE_CLIENT_ID` are set to your Google Cloud OAuth 2.0 Client ID.
- [ ] HTTPS/TLS is terminated in front of Uvicorn and `ROGERS_COOKIE_SECURE=true` is set.
- [ ] `ROGERS_SESSION_TTL_HOURS` is set appropriately (default `24`).

## 2. Encryption & Master Key Management
- [ ] For Windows single-machine local use: verify `data/security/.master_key.dpapi` is backed up or `ROGERS_MASTER_KEY` is stored in a secure password manager/secret store.
- [ ] For Linux/container/cloud deployments: generate a 32-byte base64 key and inject via `ROGERS_MASTER_KEY` (do **not** rely on `.master_key.bin` inside ephemeral containers).
- [ ] Confirm `data/security/` and `*.dpapi` are excluded from Git and container build contexts.

## 3. Network, CORS & Headers
- [ ] `ROGERS_CORS_ORIGINS` is set to your exact production origin(s).
- [ ] Reverse proxy sets `X-Forwarded-Proto: https` and enforces TLS 1.2+.
- [ ] Verify response headers include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy`.

## 4. Storage, Concurrency & Privacy
- [ ] Run with a single Uvicorn worker while using JSON file storage, OR migrate to SQLite (WAL) / PostgreSQL for multi-worker deployments.
- [ ] Complete human/legal review of `PRIVACY_AND_COMPLIANCE.md` and publish a deployment-specific Privacy Notice & grievance contact.
- [ ] Configure automated backup expiration (<= 30 days) for external backups so deleted accounts are purged from backups.

## 5. Pre-Release Tooling (Run in Networked Environment)
- [ ] `pip-audit` (Python dependencies)
- [ ] `npm audit` (Frontend dependencies)
- [ ] `bandit -r backend/app`
- [ ] `semgrep scan --config auto .`
- [ ] `gitleaks detect`
