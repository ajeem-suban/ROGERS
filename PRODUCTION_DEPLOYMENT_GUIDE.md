# ROGERS — Production Deployment Guide

## 1. Prerequisites
- Python 3.11+ (`backend\.venv` or `.venv`)
- Node.js 18+ (for building `frontend/dist`)
- Reverse proxy with HTTPS/TLS termination (e.g., nginx, Caddy, or cloud load balancer)

## 2. Build Frontend with Google Client ID
```powershell
cd D:\ROGERS\frontend
$env:VITE_GOOGLE_CLIENT_ID="<your-google-oauth-client-id>"
npm ci
npm run build
```

## 3. Configure Production Environment
Set the variables listed in [ENVIRONMENT_CONFIGURATION.md](ENVIRONMENT_CONFIGURATION.md) (including `ROGERS_ENV=production`, `ROGERS_REQUIRE_AUTH=true`, `ROGERS_COOKIE_SECURE=true`, `ROGERS_GOOGLE_CLIENT_ID`, `ROGERS_CORS_ORIGINS`, and `ROGERS_MASTER_KEY`).

## 4. Launch Backend (Mandatory Single-Worker Mode)
```powershell
cd D:\ROGERS\backend
.\.venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

> **CRITICAL:** Do **not** run `--workers > 1` while using local JSON persistence. File locks (`threading.RLock`) and rate-limit buckets are in-process only.

## 5. Post-Launch Smoke Checks
1. `GET https://your-domain.example.com/health` -> `200 {"status":"OK"}`
2. `GET https://your-domain.example.com/api/auth/config` -> `{"google_configured": true, ...}`
3. Confirm unauthenticated `GET /api/projects` returns `401`.
4. Sign in via Google OIDC and test adding, masking, and deleting a key in Account Settings.
