# ROGERS — Production Deployment Checklist

**Status:** `READY FOR CONTROLLED DEPLOYMENT` (with `--workers 1` single-process restriction).

## Required Production Environment Variables
- `ROGERS_ENV=production`
- `ROGERS_REQUIRE_AUTH=true`
- `ROGERS_COOKIE_SECURE=true`
- `ROGERS_GOOGLE_CLIENT_ID=<google-oauth-client-id>`
- `VITE_GOOGLE_CLIENT_ID=<google-oauth-client-id>` (set before `npm run build`)
- `ROGERS_CORS_ORIGINS=https://your-domain.example.com` (explicit `scheme://host[:port]`, no wildcards)
- `ROGERS_MASTER_KEY=<32-byte-base64-key>` (for Linux/container/portable deployments; Windows local can use DPAPI)
- `ROGERS_TRUSTED_PROXIES=<reverse-proxy-ip>` (if behind nginx/Caddy/LB)

## Production Launch Command (Single-Worker Requirement)
```powershell
cd D:\ROGERS\backend
.\.venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```
*(Run behind an HTTPS-terminating reverse proxy. Do **not** increase `--workers` above `1` while using JSON file persistence.)*

## Operational & Legal Pre-Launch Items
- [ ] Verify HTTPS/TLS termination at reverse proxy and `X-Forwarded-For` from `ROGERS_TRUSTED_PROXIES`.
- [ ] Upgrade `certifi>=2026.10.18` and `pip>=26.2.0` in `.venv`, and run `semgrep`, `gitleaks`, and `npm audit` in CI.
- [ ] Complete human/legal review of `PRIVACY_AND_COMPLIANCE.md` and publish Privacy Policy & grievance contact.
