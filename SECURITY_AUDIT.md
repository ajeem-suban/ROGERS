# ROGERS — Security Audit Report

**Audit Date:** 2026-12-09
**Target:** `D:\ROGERS` (FastAPI Backend + React/TypeScript/Vite Frontend)
**Scope:** Application source code (`backend/app`, `frontend/src`), dependency manifests, configuration files, and local runtime HTTP endpoints.

---

## 1. Audit Methodology & Tools

| Tool | Status | Version / Details | Output Artifact |
|------|--------|-------------------|-----------------|
| **Ruff (`--select S,E9,F63,F7,F82`)** | Executed | Installed (`ruff.exe`); Flake8-bandit (`S`) + critical AST/undefined-name checks | `security-reports/ruff-security.json`, `security-reports/ruff-security-retest.json` |
| **Secret Pattern Scan (PowerShell)** | Executed | Regex scan for Google/OpenAI/GitHub/AWS keys and private keys across `backend/`, `frontend/src/`, `data/` | Inline verification (0 matches) |
| **Manual OWASP Top 10 Review** | Executed | Code-level audit of `main.py`, `routes/projects.py`, `git/service.py`, `delivery/service.py`, `storage.py`, `frontend/src/` | Documented below |
| **Live HTTP Header & CORS Probe** | Executed | Verified against running Uvicorn instance on `http://127.0.0.1:8000` | `tests/test_security_and_health.py` |
| **npm audit** | Blocked (Offline) | Failed with `ENOTFOUND registry.npmjs.org` due to offline sandbox | `security-reports/npm-audit.json` |
| **Trivy / Semgrep / Gitleaks / OWASP ZAP** | Not Installed | Binaries not present on local PATH or standard Windows install directories | Documented limitation |

---

## 2. OWASP Top 10 (2021) Review Summary

- **A01 — Broken Access Control:** Path traversal checks existed in `git/service.py` (`resolve_and_validate_project_repo`) and `implementation/service.py`, but were missing in `main.py` (`serve_spa`) and `routes/projects.py` (`download_package`). **Remediated** with `.resolve().is_relative_to(...)` containment checks. Note: ROGERS is currently a local single-user developer tool without user authentication/RBAC; multi-user deployment would require OAuth + per-user authorization.
- **A02 — Cryptographic Failures:** No hardcoded secrets or private keys found in source or `data/projects.json`. Google OAuth credentials are not configured and not embedded in frontend assets.
- **A03 — Injection:** `subprocess.run` calls use argument lists with `shell=False`. However, `git/service.py` did not reject `-`-prefixed remote names, branch names, or URLs (Git CLI argument injection). **Remediated** in `add_remote` and `push_to_remote`. Frontend has zero `dangerouslySetInnerHTML`, `eval()`, or `innerHTML` sinks.
- **A04 — Insecure Design:** Google Sign-In placeholder intentionally refuses to simulate authentication when credentials are missing.
- **A05 — Security Misconfiguration:** `CORSMiddleware` previously used `allow_origins=["*"]` with `allow_credentials=True`, and responses lacked standard security headers. **Remediated** by scoping CORS origins to explicit localhost dev origins (extensible via `ROGERS_CORS_ORIGINS`) and adding security headers middleware (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`).
- **A06 — Vulnerable and Outdated Components:** `npm audit` and `pip-audit`/`trivy` could not query online advisory databases in the offline environment.
- **A07 — Identification and Authentication Failures:** Google OAuth is intentionally unconfigured (placeholder modal only). No fake sessions or bypasses exist.
- **A08 — Software and Data Integrity Failures:** Atomic JSON persistence in `storage.py` hardened with `threading.RLock` and Windows `PermissionError` retry.
- **A09 — Security Logging and Monitoring Failures:** `ruff` flagged several `try/except: pass` (`S110`) blocks in non-critical parsers/scanners; left non-fatal where intentional, and `F821` undefined `Any` in `delivery/service.py` was fixed.
- **A10 — Server-Side Request Forgery (SSRF):** `git/service.py` restricts remote URLs to `https://`, `git@`, and `ssh://`, rejecting `file://` and local paths.

---

## 3. Confirmed Findings & Remediation Log

| ID | Severity | Affected File | Root Cause & Impact | Fix Applied | Retest Result |
|----|----------|---------------|---------------------|-------------|---------------|
| **SEC-01** | High | `backend/app/main.py` | `allow_origins=["*"]` with `allow_credentials=True` allowed any external site to issue credentialed cross-origin API requests. | Scoped `allow_origins` to localhost dev origins + `ROGERS_CORS_ORIGINS` env var; restricted methods/headers. | **Verified** via `test_cors_restricts_untrusted_origin` (Pass). |
| **SEC-02** | Medium | `backend/app/main.py` | Missing HTTP security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`). | Added `add_security_headers` HTTP middleware. | **Verified** via live HTTP probe and `test_health_endpoint_returns_ok_json` (Pass). |
| **SEC-03** | Medium | `backend/app/main.py`, `backend/app/routes/projects.py` | `serve_spa` and `download_package` did not enforce `.resolve().is_relative_to(...)` containment. | Added canonical path containment checks returning HTTP 403 on escape. | **Verified** via `pytest` and code review. |
| **SEC-04** | Medium | `backend/app/git/service.py` | `add_remote` and `push_to_remote` did not block `-`-prefixed values or whitespace in remote/branch/URL inputs (Git CLI flag injection). | Added validation rejecting leading `-` and whitespace in remote names, branch names, and URLs. | **Verified** via `pytest` (`test_slice6.py` Pass). |
| **SEC-05** | Low | `backend/app/delivery/service.py` | `Any` used in type annotations without import (`F821`). | Added `Any` to `typing` import. | **Verified** via `ruff` retest (0 `F821` errors). |

---

## 4. Remaining Risks & Recommendations

1. **Offline Scanner Limitations:** Run `trivy repo D:\ROGERS`, `semgrep scan --config auto D:\ROGERS`, `gitleaks dir D:\ROGERS`, `npm audit`, and `pip-audit` in a networked environment before any public or production deployment.
2. **Authentication Gate:** ROGERS currently runs as a local single-user tool without auth middleware on `/api/projects`. Configure Google OAuth (`VITE_GOOGLE_CLIENT_ID` + backend token verification) before exposing beyond localhost.
3. **Dead Untracked Files:** `backend/app/routes/git.py`, `backend/app/deployment/registry.py`, `backend/app/deployment/providers/vercel_provider.py`, and `backend/app/models/deployment.py` are unreferenced by `main.py` and should be cleaned up or completed before future feature work.
