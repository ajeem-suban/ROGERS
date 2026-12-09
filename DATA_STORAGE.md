# ROGERS — Data Storage Architecture

**Last Updated:** 2026-12-09

ROGERS uses **local JSON file persistence** with zero external database subscriptions.

## Directory & File Layout

| Path | Purpose | Sensitive Data Handling |
|------|---------|-------------------------|
| `data/projects.json` | Active ROGERS projects (`ProjectStorage`) | Stores optional `owner_user_id` for per-user isolation; legacy local projects have `owner_user_id: null` |
| `data/security/users.json` | User profiles & `sub_index` (`UserStore`) | Keyed by internal UUID `id`; indexed by immutable Google `sub` |
| `data/security/sessions.json` | Session records (`SessionStore`) | Stores **SHA-256 hashes only** of session & CSRF tokens; never raw tokens |
| `data/security/preferences.json` | User UI/AI preferences (`PreferencesStore`) | Keyed by internal `user_id` |
| `data/security/vaults/<user_id>.vault.json` | Isolated per-user API key vault (`VaultService`) | Contains wrapped DEK + AES-256-GCM ciphertexts + nonces + masked display strings (`sk-1••••abcd`) |
| `data/security/.master_key.dpapi` | Application Master Key (Windows) | Sealed via Windows DPAPI (`CryptProtectData`); excluded from Git |
| `data/security/audit.log.jsonl` | Security event log (`audit.py`) | Append-only JSONL; redacts all key/token/secret fields |

## Concurrency & Integrity Guarantees
- Every store write acquires a per-file `threading.RLock()`, creates a `.bak` backup of the previous valid file, writes to a PID-scoped `.tmp` file with `0o600` permissions and `os.fsync()`, and atomically replaces the target with Windows `PermissionError` retry.
- On read, if the primary JSON file is corrupted, `read_json_dict` automatically attempts recovery from `.bak`.
- **Scaling Limitation:** JSON file locking is single-process (`uvicorn` with 1 worker). Multi-process production deployments should migrate to SQLite (WAL mode) or PostgreSQL.
