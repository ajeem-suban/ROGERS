# ROGERS — Known Limitations

1. **Single-Worker Concurrency (`--workers 1`):** Local JSON persistence (`_STORAGE_LOCK`, `_STORE_LOCKS`) and in-memory `SlidingWindowRateLimiter` are single-process only. Scaling beyond 1 worker requires migrating to SQLite (WAL) or PostgreSQL + Redis.
2. **External Scanners Not Installed Locally:** `Semgrep Community Edition` and `Gitleaks` are not installed in this Windows environment; run them in CI before public release.
3. **Outdated Venv Tooling:** `pip-audit` flagged `certifi 2026.7.22` (fix `2026.10.18`) and `pip 26.0.1` (fix `26.2.0`) in `.venv` (0 CVEs in ROGERS app dependencies).
4. **Live Google OAuth Pending:** Google Sign-In is fully implemented and tested with mocked OIDC tokens, but live end-to-end verification awaits operator Google Cloud Client ID configuration.
5. **DPAPI Portability:** Windows DPAPI `.master_key.dpapi` is bound to the local Windows user and machine; use `ROGERS_MASTER_KEY` for portable or container deployments.
6. **Legal / Privacy Review:** Technical privacy controls support DPDP Act 2023 and GDPR principles, but operators must supply deployment-specific Privacy Policy text and grievance contact before public launch.
