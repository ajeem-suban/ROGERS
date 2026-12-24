import base64
import json
import os
import re
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.main import app
from backend.app.security import audit, json_store, stores, vault
from backend.app.security.provider_registry import PROVIDER_REGISTRY
from backend.app.security.provider_tester import verify_provider_credential
from backend.app.security.rate_limit import auth_rate_limiter


@pytest.fixture(autouse=True)
def isolated_cred_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    sec_dir = tmp_path / "security"
    vaults_dir = sec_dir / "vaults"
    sec_dir.mkdir(parents=True, exist_ok=True)
    vaults_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(json_store, "SECURITY_DATA_DIR", sec_dir)
    monkeypatch.setattr(stores, "USERS_FILE", sec_dir / "users.json")
    monkeypatch.setattr(stores, "SESSIONS_FILE", sec_dir / "sessions.json")
    monkeypatch.setattr(stores, "PREFERENCES_FILE", sec_dir / "preferences.json")
    monkeypatch.setattr(audit, "AUDIT_LOG_FILE", sec_dir / "audit.log.jsonl")
    monkeypatch.setattr(vault, "VAULTS_DIR", vaults_dir)
    monkeypatch.setattr(vault, "DPAPI_MASTER_KEY_FILE", sec_dir / ".master_key.dpapi")
    monkeypatch.setattr(vault, "FALLBACK_MASTER_KEY_FILE", sec_dir / ".master_key.bin")

    monkeypatch.setenv("ROGERS_MASTER_KEY", base64.b64encode(os.urandom(32)).decode("ascii"))
    monkeypatch.setenv("ROGERS_GOOGLE_CLIENT_ID", "test-cid.apps.googleusercontent.com")
    auth_rate_limiter.reset()
    yield tmp_path
    auth_rate_limiter.reset()


async def _sign_in(ac: AsyncClient, sub: str, email: str):
    claims = {
        "iss": "https://accounts.google.com",
        "aud": "test-cid.apps.googleusercontent.com",
        "sub": sub,
        "email": email,
        "email_verified": True,
        "name": email.split("@")[0],
    }
    with patch("backend.app.routes.auth.verify_google_id_token", return_value=claims):
        res = await ac.post("/api/auth/google", json={"credential": "mock.google.token"})
        assert res.status_code == 200
        return res.json(), dict(res.cookies)


# ---------------------------------------------------------------------------
# A. Credential Storage & Backward Compatibility Tests
# ---------------------------------------------------------------------------

def test_storage_accepts_diverse_provider_formats_without_prefix_assumptions():
    mk = vault.get_master_key()
    uid = "user_storage_001"

    # Gemini key without AIza prefix
    g_meta = vault.VaultService.add_credential(uid, "gemini", "Gem Custom", "custom-gemini-key-987654321", master_key=mk)
    q_meta = vault.VaultService.add_credential(uid, "groq", "Groq", "custom-groq-token-12345678", master_key=mk)
    o_meta = vault.VaultService.add_credential(uid, "openrouter", "OR", "sk-or-v1-1234567890abcdef", master_key=mk)
    c_meta = vault.VaultService.add_credential(
        uid, "cloudflare", "CF", "cf-token-1234567890abcdef", account_id="cf_account_12345678", master_key=mk
    )

    assert g_meta.provider == "gemini"
    assert q_meta.provider == "groq"
    assert o_meta.provider == "openrouter"
    assert c_meta.has_account_id is True

    # Plaintext secrets and Account ID must never appear in vault JSON
    raw_vault_text = (vault.VAULTS_DIR / f"{uid}.vault.json").read_text(encoding="utf-8")
    assert "custom-gemini-key-987654321" not in raw_vault_text
    assert "cf-token-1234567890abcdef" not in raw_vault_text
    assert "cf_account_12345678" not in raw_vault_text


def test_storage_validation_rejects_empty_whitespace_oversized_and_preserves_on_failure():
    mk = vault.get_master_key()
    uid = "user_storage_002"

    for bad_key in ("", "   ", "short", "has space 1234", "x" * 513):
        with pytest.raises(vault.VaultValidationError):
            vault.VaultService.add_credential(uid, "gemini", "Bad", bad_key, master_key=mk)

    # Cloudflare requires account_id; non-Cloudflare rejects account_id
    with pytest.raises(vault.VaultValidationError):
        vault.VaultService.add_credential(uid, "cloudflare", "CF", "valid-token-12345", master_key=mk)
    with pytest.raises(vault.VaultValidationError):
        vault.VaultService.add_credential(uid, "gemini", "Gem", "valid-token-12345", account_id="12345678", master_key=mk)

    # Partial Cloudflare updates preserve the other secret; failed update does not corrupt
    cf = vault.VaultService.add_credential(
        uid, "cloudflare", "CF Orig", "cf-tok-orig-12345", account_id="acct-orig-12345", master_key=mk
    )
    vault.VaultService.update_credential(uid, cf.id, label="CF Renamed", master_key=mk)
    _, k1, a1 = vault.VaultService.decrypt_credential_details(uid, cf.id, master_key=mk)
    assert (k1, a1) == ("cf-tok-orig-12345", "acct-orig-12345")

    vault.VaultService.update_credential(uid, cf.id, raw_api_key="cf-tok-new-67890", master_key=mk)
    _, k2, a2 = vault.VaultService.decrypt_credential_details(uid, cf.id, master_key=mk)
    assert (k2, a2) == ("cf-tok-new-67890", "acct-orig-12345")

    with pytest.raises(vault.VaultValidationError):
        vault.VaultService.update_credential(uid, cf.id, raw_api_key="bad", master_key=mk)
    _, k3, a3 = vault.VaultService.decrypt_credential_details(uid, cf.id, master_key=mk)
    assert (k3, a3) == ("cf-tok-new-67890", "acct-orig-12345")


def test_legacy_record_compatibility_and_dek_rotation_with_cloudflare():
    mk = vault.get_master_key()
    uid = "user_legacy_001"
    cf = vault.VaultService.add_credential(
        uid, "cloudflare", "CF", "cf-secret-12345678", account_id="cf-acct-12345678", master_key=mk
    )
    new_ver = vault.VaultService.rotate_user_dek(uid, master_key=mk)
    assert new_ver == 2
    prov, key, aid = vault.VaultService.decrypt_credential_details(uid, cf.id, master_key=mk)
    assert (prov, key, aid) == ("cloudflare", "cf-secret-12345678", "cf-acct-12345678")


# ---------------------------------------------------------------------------
# B. Provider Verification Classification Tests (Mocked HTTP)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("provider_id", ["gemini", "groq", "openrouter", "cloudflare"])
async def test_provider_verification_classifications(provider_id: str):
    secret = "super-secret-provider-key-999"
    aid = "acct_1234567890" if provider_id == "cloudflare" else None

    async def _run_with_status(status_code: int, body: dict | None = None):
        def handler(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(status_code, json=body or {"error": {"message": f"raw {secret}"}})

        return await verify_provider_credential(
            provider_id, secret, account_id=aid, transport=httpx.MockTransport(handler)
        )

    assert (await _run_with_status(200, {"data": []})).status == "accepted"
    assert (await _run_with_status(401)).status == "rejected"
    if provider_id == "gemini":
        assert (await _run_with_status(400, {"error": {"status": "INVALID_ARGUMENT", "message": "API_KEY_INVALID"}})).status == "rejected"

    for code in (403, 429, 500, 503):
        res = await _run_with_status(code)
        assert res.status == "unknown"
        assert secret not in res.message

    # Timeout & network error -> unknown
    def timeout_handler(_req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    res_to = await verify_provider_credential(
        provider_id, secret, account_id=aid, transport=httpx.MockTransport(timeout_handler)
    )
    assert res_to.status == "unknown"
    assert secret not in res_to.message

    def net_handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("dns failed", request=req)

    res_net = await verify_provider_credential(
        provider_id, secret, account_id=aid, transport=httpx.MockTransport(net_handler)
    )
    assert res_net.status == "unknown"


# ---------------------------------------------------------------------------
# C. API Security & Provider Registry Contract Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_api_keys_route_cloudflare_and_cross_user_isolation():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        auth_a, cookies_a = await _sign_in(ac, "sub-cred-a", "a@example.com")
        auth_b, cookies_b = await _sign_in(ac, "sub-cred-b", "b@example.com")

        res_add = await ac.post(
            "/api/keys",
            cookies=cookies_a,
            headers={"X-CSRF-Token": auth_a["csrf_token"]},
            json={
                "provider": "cloudflare",
                "label": "CF Prod",
                "api_key": "cf-live-secret-123456",
                "account_id": "cf-acct-id-987654",
            },
        )
        assert res_add.status_code == 201
        assert "cf-live-secret-123456" not in res_add.text
        assert "cf-acct-id-987654" not in res_add.text
        cred_id = res_add.json()["id"]

        # User B cannot test User A's credential
        res_b_test = await ac.post(
            f"/api/keys/{cred_id}/test",
            cookies=cookies_b,
            headers={"X-CSRF-Token": auth_b["csrf_token"]},
        )
        assert res_b_test.status_code == 404

        # Providers endpoint matches registry
        res_prov = await ac.get("/api/keys/providers")
        assert res_prov.status_code == 200
        assert {p["id"] for p in res_prov.json()} == set(PROVIDER_REGISTRY.keys())


def test_provider_registry_and_frontend_contract_sync():
    for pid, cap in PROVIDER_REGISTRY.items():
        assert cap.id == pid
        assert cap.timeout_seconds > 0
        assert cap.verification_method in ("GET", "POST", "NONE")

    repo_root = Path(__file__).resolve().parents[1]
    types_ts = (repo_root / "frontend" / "src" / "types.ts").read_text(encoding="utf-8")
    m = re.search(r"export type SupportedProvider =([^;]+);", types_ts, re.S)
    assert m is not None
    fe_providers = set(re.findall(r"'([a-z]+)'", m.group(1)))
    assert fe_providers == set(PROVIDER_REGISTRY.keys())
