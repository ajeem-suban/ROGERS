# ROGERS — Threat Model

**Last Updated:** 2026-12-09

## 1. Assets Protected
1. **User API Credentials** (OpenAI, Gemini, Anthropic, Hugging Face, Groq keys)
2. **Application Master Key (KEK)** and **Per-User DEKs**
3. **User Identity & Session Tokens** (`rogers_session`, `rogers_csrf`, `google_sub`)
4. **User-Owned Projects** (`data/projects.json`, `generated_projects/`)

## 2. Threat Matrix & Mitigations

| Threat | Vector | Mitigation | Residual Risk |
|--------|--------|------------|---------------|
| **Forged / Spoofed Login** | Attacker sends crafted JWT or arbitrary email/sub to `/api/auth/google` | Backend verifies signature, `iss`, `aud`, `exp`, `email_verified`, and `sub` via `google-auth` | Requires valid `ROGERS_GOOGLE_CLIENT_ID` in deployment |
| **Cross-User Data Access (IDOR)** | User B requests User A's `/api/keys/{id}` or `/api/projects/{id}` | Server-side session user ID check on every route (`enforce_project_isolation`, `VaultService`); returns `404` | Low; covered by automated cross-user tests |
| **Ciphertext Substitution** | Attacker copies User A's encrypted credential blob into User B's vault | AES-256-GCM AAD binds each ciphertext to `user_id + credential_id + provider + key_version` | Low; verified by `test_vault_blocks_cross_user_ciphertext_substitution` |
| **Plaintext Key Leakage** | Keys leaked via API GET, browser storage, logs, or temp files | GET endpoints return masked keys only; React never writes keys to `localStorage`/`sessionStorage`; `audit.py` redacts key fields | Low; decryption occurs only in memory during authorized test/use |
| **CSRF on Cookie Sessions** | Malicious site triggers state-changing `POST`/`DELETE` using browser cookie | `SameSite=Lax` cookie + mandatory `X-CSRF-Token` header verified via `hmac.compare_digest` | Low |
| **Brute-Force / Auth Flooding** | Automated requests to `/api/auth/google` | Sliding-window rate limiter (`15 req / 60s` per client) | In-memory limiter resets on process restart (single-node) |
| **Concurrent JSON Write Corruption** | Simultaneous requests corrupting `users.json`, `sessions.json`, or `projects.json` | `threading.RLock()` + atomic `.tmp` + `os.fsync` + `.bak` recovery | Single-process concurrency only; multi-worker deployment should migrate to SQLite/PostgreSQL |
