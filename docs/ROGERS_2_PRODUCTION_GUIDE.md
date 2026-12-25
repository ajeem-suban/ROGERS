# ROGERS 2.0 — Production Architecture, Deployment & Lifecycle Guide

## 1. Six-Avenger Engineering System
| Agent | Identity | Department | Theme | Default Permissions |
|---|---|---|---|---|
| `steve_rogers` | Captain America | ROGERS CENTRAL COMMAND | Red, Blue, White | Orchestration, task assignment, stage approvals |
| `tony_stark` | Iron Man | STARK SYSTEMS & ARCHITECTURE LAB | Red | Architecture & design |
| `bruce_banner` | Hulk | BANNER CORE ENGINEERING & HULK REPAIR UNIT | Green (Normal) / Red (Hulk Smash) | Authorized project file changes; cannot self-approve |
| `natasha_romanoff` | Black Widow | BLACK WIDOW VERIFICATION & RED SIREN UNIT | Black, Orange | Real test execution, security audit, release blocking |
| `clint_barton` | Hawkeye | HAWKEYE ACCURACY & PRECISION DIVISION | Purple, Black | Strictly read-only evidence & requirement verification |
| `thor` | Thor | ASGARDIAN INFRASTRUCTURE & RELIABILITY DIVISION | Gold, Royal Blue, Silver | Read-only monitoring; elevated infra requires explicit approval |

## 2. Storage & Concurrency Evaluation
- **Current Engine**: `ProjectStorage` (`data/projects.json` with `threading.RLock()` and atomic `.tmp -> replace`), `data/security/` JSON stores, JSONL event logs (`data/events/`).
- **Suitability**: Appropriate for **single-instance / single-worker (`--workers 1`)** local or small-team deployments (matches `Dockerfile` `CMD` with `--workers 1` and in-process `MissionEventBus` SSE queues).
- **Migration Plan (for multi-worker horizontal scale)**:
  1. Migrate `ProjectStorage` and `UserStore`/`SessionStore` to **PostgreSQL** (via SQLAlchemy + Alembic) and `MissionEventBus` to **Redis Pub/Sub**.
  2. Back up `data/` before migration; keep JSON export/import reversible.

## 3. Project Delivery, Installation Guide & Post-Delivery Support
- **Packaging (`POST /api/projects/{id}/package`)**: Builds a clean `.zip` excluding `.env`, `.git`, `.venv`, `node_modules`, `__pycache__`, symlinks, and `.pem`/`.key` files; embeds `VERIFICATION_REPORT.md` and `SETUP_GUIDE.md`; verifies CRC via `testzip()` and clean temporary extraction.
- **Versioned Downloads (`GET /api/projects/{id}/package/download?version=v1.0.0`)**: Preserves all prior ZIP versions in `package_versions`.
- **Installation Guide (`GET /api/projects/{id}/delivery/install-guide`)**: Derives 7-step prerequisites, install commands, `.env.example` variables, and run/verify commands directly from project manifests.
- **Post-Delivery Bug Support (`POST /api/projects/{id}/support/bugs`)**: Redacts secrets/tokens from user diagnostics, triages via Steve Rogers, runs Natasha reproduction + Bruce repair + Clint verification, and packages a new semantic version (`v1.0.1`).

## 4. Deployment Architecture & Rollback
- **Prepared Artifacts**: `Dockerfile` (multi-stage Node 20 + Python 3.11-slim), `docker-compose.yml` (persisting `rogers_data`, `rogers_generated`, `rogers_dist`), `.env.example`, `/health` and `/api/readiness` probes, and `X-Request-ID` correlation headers.
- **Production Requirements**: Set `ROGERS_ENV=production`, `ROGERS_REQUIRE_AUTH=true`, `ROGERS_COOKIE_SECURE=true`, `ROGERS_GOOGLE_CLIENT_ID`, `ROGERS_MASTER_KEY` (on Linux/Docker), and HTTPS-only `ROGERS_CORS_ORIGINS`.
- **Rollback**: Stop the new container/process, restore `data/` and `dist_packages/` from pre-deploy backup, and redeploy the previous image tag or `git checkout main`.

## 5. Exact Local Run Commands
```powershell
# Backend (from D:\ROGERS)
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000

# Frontend dev server (from D:\ROGERS\frontend)
npm run dev

# Verification suites
.venv\Scripts\python.exe -m pytest -q
cd frontend; npm test -- --run; npm run build
```
