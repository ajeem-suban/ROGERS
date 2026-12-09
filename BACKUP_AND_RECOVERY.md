# ROGERS — Backup, Key Rotation & Recovery Guide

**Last Updated:** 2026-12-09 (Phase 9 Release Candidate)

## 1. Master Key Protection & Recovery Limitations
- On Windows, if `ROGERS_MASTER_KEY` is not set, ROGERS seals a 256-bit Master Key using **Windows DPAPI** (`CryptProtectData`) to `data/security/.master_key.dpapi`.
- **DPAPI Limitation:** A DPAPI-sealed key can only be unsealed by the **same Windows user account on the same machine**.
- **Honest Recovery Warning:** If `data/security/.master_key.dpapi` is deleted or the Windows user profile is lost **and** you did not back up `ROGERS_MASTER_KEY`, **all encrypted API keys in `data/security/vaults/` are permanently unrecoverable**. Users would need to re-enter their provider API keys.
- **Recommended Backup:** For portable or server deployments, generate a 32-byte base64 key, store it in your OS password manager or secure environment variable `ROGERS_MASTER_KEY`, and back it up offline separately from `data/security/vaults/`.

## 2. Key Rotation
- **Per-User DEK Rotation:** Authenticated users can click **Rotate Vault DEK** in Account Settings (calls `POST /api/keys/rotate-dek`), which generates a fresh 256-bit DEK and re-encrypts all credentials with fresh nonces.
- **Master Key Rotation:** Call `VaultService.rotate_master_key(old_master_key, new_master_key)` to re-wrap every user vault's DEK without decrypting/changing user secrets, then update `ROGERS_MASTER_KEY` (or re-seal with DPAPI).

## 3. Data Backup & Restore
- **What to back up:** `data/projects.json`, `data/security/users.json`, `data/security/preferences.json`, `data/security/vaults/*.vault.json` (ciphertext only — safe at rest when Master Key is stored separately).
- **Do NOT back up plaintext secrets:** ROGERS never writes unencrypted credential backups.
- **Corrupted JSON Recovery:** Each store maintains a `.bak` sibling file. If both primary and `.bak` are corrupted, `JsonStoreCorruptedError` is raised rather than silently overwriting data.
- **Backup Expiration:** When a user deletes their account, live files are erased immediately; any external backups should be purged/expired within 30 days.
