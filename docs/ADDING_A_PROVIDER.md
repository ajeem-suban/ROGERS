# Adding a New AI Provider to ROGERS

Follow this mandatory 10-step checklist before adding any provider:

1. **Official API Documentation:** Confirm the official authentication header/scheme and a non-generation verification endpoint (e.g., `/models` or `/auth/key`).
2. **Provider Capability Registry:** Add a `ProviderCapability` entry to `PROVIDER_REGISTRY` in `backend/app/security/provider_registry.py` with explicit `timeout_seconds` and `requires_account_id`.
3. **Pydantic Schema:** Add the provider ID to `SupportedProvider` in `backend/app/security/models.py`.
4. **Secure Storage:** Use `VaultService` AES-256-GCM encryption. Never add rigid prefix regexes that could reject valid keys; if multiple fields are required (like Cloudflare Account ID + Token), encrypt a versioned JSON payload.
5. **Verification Classification:** Ensure `provider_tester.py` classifies `2xx` -> `accepted`, `401` (or documented invalid-key status) -> `rejected`, and `403`/`429`/`5xx`/timeouts/network errors -> `unknown`.
6. **Frontend Types & UI:** Add the provider ID to `SupportedProvider` in `frontend/src/types.ts` and `PROVIDERS` in `AccountSettingsModal.tsx`.
7. **Mocked Unit Tests:** Add storage, verification (`accepted`/`rejected`/`unknown`), and secret-redaction tests in `tests/test_credential_system.py` (never use real API keys).
8. **Contract Tests:** Run `test_provider_registry_and_frontend_contract_sync` to confirm frontend/backend parity.
9. **Security Review:** Verify zero plaintext leakage in logs, audit metadata, exceptions, and `localStorage`.
10. **Full Regression Run:** Run `pytest -q`, `npx tsc --noEmit`, and `npm run build`.
