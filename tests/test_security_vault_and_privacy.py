import base64
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.main import app
from backend.app.security import audit, json_store, stores, vault
from backend.app.security.rate_limit import auth_rate_limiter
from backend.app.storage import ProjectStorage


@pytest.fixture(autouse=True)
def isolated_security_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isolates security stores, vaults, audit logs, and master key in a temp directory."""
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

    test_mk = base64.b64encode(os.urandom(32)).decode("ascii")
    monkeypatch.setenv("ROGERS_MASTER_KEY", test_mk)
    monkeypatch.setenv("ROGERS_GOOGLE_CLIENT_ID", "test-google-client-id.apps.googleusercontent.com")
    auth_rate_limiter.reset()
    yield tmp_path
    auth_rate_limiter.reset()


def _mock_google_claims(sub: str, email: str, name: str):
    return {
        "iss": "https://accounts.google.com",
        "aud": "test-google-client-id.apps.googleusercontent.com",
        "sub": sub,
        "email": email,
        "email_verified": True,
        "name": name,
        "picture": "https://example.com/avatar.png",
    }


async def _sign_in_user(ac: AsyncClient, sub: str, email: str, name: str):
    with patch(
        "backend.app.routes.auth.verify_google_id_token",
        return_value=_mock_google_claims(sub, email, name),
    ):
        res = await ac.post("/api/auth/google", json={"credential": "valid.mock.google.token"})
        assert res.status_code == 200
        return res.json(), dict(res.cookies)


# ---------------------------------------------------------------------------
# 1. Encryption & Vault Tests
# ---------------------------------------------------------------------------

def test_vault_round_trip_and_nonce_uniqueness():
    mk = vault.get_master_key()
    uid = "user_vault_test_001"
    meta1 = vault.VaultService.add_credential(uid, "openai", "Key 1", ("sk-" + ("_" * 16)), master_key=mk)
    meta2 = vault.VaultService.add_credential(uid, "openai", "Key 2", ("sk-" + ("_" * 16)), master_key=mk)

    assert meta1.masked_key != ("sk-" + ("_" * 16))
    assert "••••" in meta1.masked_key

    raw_vault = json.loads((vault.VAULTS_DIR / f"{uid}.vault.json").read_text(encoding="utf-8"))
    c1 = raw_vault["credentials"][meta1.id]
    c2 = raw_vault["credentials"][meta2.id]
    assert c1["nonce"] != c2["nonce"]
    assert c1["ciphertext"] != c2["ciphertext"]
    assert ("sk-" + ("_" * 16)) not in json.dumps(raw_vault)

    prov, secret = vault.VaultService.decrypt_credential(uid, meta1.id, master_key=mk)
    assert prov == "openai"
    assert secret == ("sk-" + ("_" * 16))


def test_vault_wrong_master_key_and_tampered_ciphertext():
    mk = vault.get_master_key()
    uid = "user_vault_test_002"
    meta = vault.VaultService.add_credential(uid, "gemini", "Gemini", "AIzaSyTestKey123456789012345", master_key=mk)

    wrong_mk = os.urandom(32)
    with pytest.raises(vault.VaultCryptoError):
        vault.VaultService.decrypt_credential(uid, meta.id, master_key=wrong_mk)

    # Tamper with ciphertext / tag
    vpath = vault.VAULTS_DIR / f"{uid}.vault.json"
    raw = json.loads(vpath.read_text(encoding="utf-8"))
    ct_bytes = bytearray(base64.b64decode(raw["credentials"][meta.id]["ciphertext"]))
    ct_bytes[-1] ^= 0xFF
    raw["credentials"][meta.id]["ciphertext"] = base64.b64encode(bytes(ct_bytes)).decode("ascii")
    vpath.write_text(json.dumps(raw), encoding="utf-8")

    with pytest.raises(vault.VaultCryptoError):
        vault.VaultService.decrypt_credential(uid, meta.id, master_key=mk)


def test_vault_blocks_cross_user_ciphertext_substitution():
    mk = vault.get_master_key()
    uid_a = "user_alpha_0001"
    uid_b = "user_bravo_0002"
    meta_a = vault.VaultService.add_credential(uid_a, "openai", "A Key", "sk-alpha12345678901234", master_key=mk)
    vault.VaultService.add_credential(uid_b, "openai", "B Key", "sk-bravo12345678901234", master_key=mk)

    raw_a = json.loads((vault.VAULTS_DIR / f"{uid_a}.vault.json").read_text(encoding="utf-8"))
    raw_b = json.loads((vault.VAULTS_DIR / f"{uid_b}.vault.json").read_text(encoding="utf-8"))

    # Copy User A's encrypted credential record into User B's vault
    raw_b["credentials"][meta_a.id] = raw_a["credentials"][meta_a.id]
    (vault.VAULTS_DIR / f"{uid_b}.vault.json").write_text(json.dumps(raw_b), encoding="utf-8")

    # Even if User B's DEK is valid, decrypting A's ciphertext must fail AAD / tag verification
    with pytest.raises(vault.VaultCryptoError):
        vault.VaultService.decrypt_credential(uid_b, meta_a.id, master_key=mk)


def test_vault_dek_and_master_key_rotation():
    mk1 = os.urandom(32)
    mk2 = os.urandom(32)
    uid = "user_rotate_001"
    meta = vault.VaultService.add_credential(uid, "anthropic", "Claude", ("sk-ant-" + ("_" * 16)), master_key=mk1)

    new_ver = vault.VaultService.rotate_user_dek(uid, master_key=mk1)
    assert new_ver == 2
    _, sec1 = vault.VaultService.decrypt_credential(uid, meta.id, master_key=mk1)
    assert sec1 == ("sk-ant-" + ("_" * 16))

    rotated_count = vault.VaultService.rotate_master_key(mk1, mk2)
    assert rotated_count == 1
    with pytest.raises(vault.VaultCryptoError):
        vault.VaultService.decrypt_credential(uid, meta.id, master_key=mk1)
    _, sec2 = vault.VaultService.decrypt_credential(uid, meta.id, master_key=mk2)
    assert sec2 == ("sk-ant-" + ("_" * 16))


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows-only")
def test_dpapi_master_key_round_trip(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("ROGERS_MASTER_KEY", raising=False)
    mk1 = vault.get_master_key()
    assert len(mk1) == 32
    assert vault.DPAPI_MASTER_KEY_FILE.exists()
    mk2 = vault.get_master_key()
    assert mk1 == mk2


# ---------------------------------------------------------------------------
# 2. Authentication, Session, CSRF, and Rate Limiting Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_google_auth_validation_failures(monkeypatch: pytest.MonkeyPatch):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        # Unconfigured Google client ID -> 503
        monkeypatch.setenv("ROGERS_GOOGLE_CLIENT_ID", "")
        res_unconf = await ac.post("/api/auth/google", json={"credential": "some.token.here"})
        assert res_unconf.status_code == 503

        monkeypatch.setenv("ROGERS_GOOGLE_CLIENT_ID", "test-google-client-id.apps.googleusercontent.com")

        # Invalid token -> 401
        with patch("backend.app.routes.auth.google_id_token.verify_oauth2_token", side_effect=ValueError("Bad token")):
            res_bad = await ac.post("/api/auth/google", json={"credential": "invalid.token.value"})
            assert res_bad.status_code == 401

        # Invalid issuer -> 401
        bad_iss_claims = _mock_google_claims("sub-1", "a@example.com", "A")
        bad_iss_claims["iss"] = "https://evil.example.com"
        with patch("backend.app.routes.auth.google_id_token.verify_oauth2_token", return_value=bad_iss_claims):
            res_iss = await ac.post("/api/auth/google", json={"credential": "bad.issuer.token"})
            assert res_iss.status_code == 401


@pytest.mark.asyncio
async def test_duplicate_account_prevention_and_session_lifecycle():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        auth1, cookies1 = await _sign_in_user(ac, "google-sub-111", "alice@example.com", "Alice")
        auth2, _ = await _sign_in_user(ac, "google-sub-111", "alice@example.com", "Alice Updated")
        assert auth1["user"]["id"] == auth2["user"]["id"]

        # Logout revokes session
        csrf = auth1["csrf_token"]
        res_out = await ac.post("/api/auth/logout", cookies=cookies1, headers={"X-CSRF-Token": csrf})
        assert res_out.status_code == 200

        # Old cookie is now rejected
        res_keys = await ac.get("/api/keys", cookies=cookies1)
        assert res_keys.status_code == 401


@pytest.mark.asyncio
async def test_expired_session_rejected():
    user = stores.UserStore.upsert_google_user(
        google_sub="sub-exp-1", email="exp@example.com", display_name="Exp", picture_url=None
    )
    raw_tok, _, rec = stores.SessionStore.create_session(user.id, ttl_hours=1)
    # Force expiry into the past
    raw_sessions = json_store.read_json_dict(stores.SESSIONS_FILE)
    raw_sessions["sessions"][rec.token_hash]["expires_at"] = (
        datetime.now(timezone.utc) - timedelta(minutes=5)
    ).isoformat()
    json_store.write_json_dict(stores.SESSIONS_FILE, raw_sessions)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.get("/api/keys", cookies={"rogers_session": raw_tok})
        assert res.status_code == 401


@pytest.mark.asyncio
async def test_csrf_and_rate_limiting():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        auth, cookies = await _sign_in_user(ac, "sub-csrf-1", "csrf@example.com", "CSRF User")

        # Missing CSRF header on state-changing POST -> 403
        res_no_csrf = await ac.post(
            "/api/keys",
            cookies=cookies,
            json={"provider": "openai", "label": "No CSRF", "api_key": "sk-1234567890abcdef"},
        )
        assert res_no_csrf.status_code == 403

        # Rate limit triggers after max_requests (15)
        for _ in range(15):
            with patch("backend.app.routes.auth.verify_google_id_token", side_effect=ValueError("bad")):
                r = await ac.post("/api/auth/google", json={"credential": "invalid.token.here"})
                if r.status_code == 429:
                    break
        else:
            r = await ac.post("/api/auth/google", json={"credential": "invalid.token.here"})
        assert r.status_code == 429


# ---------------------------------------------------------------------------
# 3. Strict User-Data Isolation & Privacy Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_cross_user_isolation_keys_and_projects():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        auth_a, cookies_a = await _sign_in_user(ac, "sub-iso-a", "a@example.com", "User A")
        auth_b, cookies_b = await _sign_in_user(ac, "sub-iso-b", "b@example.com", "User B")
        csrf_a = auth_a["csrf_token"]
        csrf_b = auth_b["csrf_token"]

        # User A adds a key (plaintext never returned)
        res_key = await ac.post(
            "/api/keys",
            cookies=cookies_a,
            headers={"X-CSRF-Token": csrf_a},
            json={"provider": "openai", "label": "A Secret", "api_key": "sk-secretkey1234567890"},
        )
        assert res_key.status_code == 201
        cred_id = res_key.json()["id"]
        assert "sk-secretkey1234567890" not in res_key.text

        # User B cannot see, test, update, or delete User A's key
        res_b_list = await ac.get("/api/keys", cookies=cookies_b)
        assert res_b_list.status_code == 200
        assert res_b_list.json() == []

        assert (await ac.post(f"/api/keys/{cred_id}/test", cookies=cookies_b, headers={"X-CSRF-Token": csrf_b})).status_code == 404
        assert (await ac.patch(f"/api/keys/{cred_id}", cookies=cookies_b, headers={"X-CSRF-Token": csrf_b}, json={"label": "Hacked"})).status_code == 404
        assert (await ac.delete(f"/api/keys/{cred_id}", cookies=cookies_b, headers={"X-CSRF-Token": csrf_b})).status_code == 404

        # User A creates a project; User B & unauthenticated cannot access it
        res_proj = await ac.post(
            "/api/projects",
            cookies=cookies_a,
            headers={"X-CSRF-Token": csrf_a},
            json={"name": "User A Private Project", "idea": "Confidential architecture"},
        )
        assert res_proj.status_code == 201
        pid = res_proj.json()["id"]
        try:
            assert (await ac.get(f"/api/projects/{pid}", cookies=cookies_b)).status_code == 404
            assert (await ac.delete(f"/api/projects/{pid}", cookies=cookies_b, headers={"X-CSRF-Token": csrf_b})).status_code == 404
            async with AsyncClient(transport=transport, base_url="http://test") as anon_ac:
                assert (await anon_ac.get(f"/api/projects/{pid}")).status_code == 401
        finally:
            ProjectStorage.delete(pid)


@pytest.mark.asyncio
async def test_privacy_export_and_account_deletion():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        auth, cookies = await _sign_in_user(ac, "sub-priv-1", "priv@example.com", "Privacy User")
        csrf = auth["csrf_token"]
        uid = auth["user"]["id"]

        await ac.post(
            "/api/keys",
            cookies=cookies,
            headers={"X-CSRF-Token": csrf},
            json={"provider": "gemini", "label": "Gem", "api_key": "AIzaSyPrivacyTest1234567890123"},
        )

        # Export excludes decrypted key
        res_exp = await ac.get("/api/privacy/export", cookies=cookies)
        assert res_exp.status_code == 200
        assert "AIzaSyPrivacyTest1234567890123" not in res_exp.text
        assert res_exp.json()["profile"]["id"] == uid
        assert len(res_exp.json()["credentials_metadata"]) == 1

        # Audit log contains no raw key
        audit_text = audit.AUDIT_LOG_FILE.read_text(encoding="utf-8")
        assert "AIzaSyPrivacyTest1234567890123" not in audit_text

        # Delete account
        res_del = await ac.request(
            "DELETE",
            "/api/privacy/account",
            cookies=cookies,
            headers={"X-CSRF-Token": csrf},
            json={"confirm": "DELETE", "delete_owned_projects": True},
        )
        assert res_del.status_code == 200
        assert stores.UserStore.get_by_id(uid) is None
        assert not (vault.VAULTS_DIR / f"{uid}.vault.json").exists()
        assert (await ac.get("/api/keys", cookies=cookies)).status_code == 401


# ---------------------------------------------------------------------------
# 4. Storage Concurrency & Corruption Recovery Tests
# ---------------------------------------------------------------------------

def test_json_store_concurrent_writes_and_backup_recovery(tmp_path: Path):
    target = tmp_path / "concurrent.json"

    def writer(idx: int):
        json_store.write_json_dict(target, {"last": idx})

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(writer, range(30)))

    data = json_store.read_json_dict(target)
    assert "last" in data

    # Corrupt primary file and verify automatic .bak recovery
    target.write_text("{corrupted json", encoding="utf-8")
    recovered = json_store.read_json_dict(target)
    assert "last" in recovered


# ---------------------------------------------------------------------------
# 5. Phase 6 Remediation Regression Tests (AUD-01 through AUD-05)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_aud01_cross_user_project_workspace_isolation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from backend.app import scaffolder
    from backend.app.models import Project

    gen_dir = tmp_path / "generated_projects"
    monkeypatch.setattr(scaffolder, "GENERATED_BASE_DIR", gen_dir)

    proj_a = Project(id="proj-a-1111", owner_user_id="user_alpha_0001", name="Shared App", idea="Alpha")
    proj_b = Project(id="proj-b-2222", owner_user_id="user_bravo_0002", name="Shared App", idea="Bravo")

    dir_a = scaffolder.resolve_project_dir(proj_a)
    dir_b = scaffolder.resolve_project_dir(proj_b)

    assert dir_a != dir_b
    assert "user_alpha_0001" in str(dir_a)
    assert "user_bravo_0002" in str(dir_b)

    # Traversal project ID is rejected
    bad_proj = Project(id="../escape", owner_user_id="user_alpha_0001", name="Bad", idea="Bad")
    with pytest.raises(ValueError):
        scaffolder.resolve_project_dir(bad_proj)


def test_aud02_concurrent_vault_writes_atomic():
    mk = vault.get_master_key()
    uid = "user_conc_0001"

    def add_one(idx: int):
        return vault.VaultService.add_credential(
            uid, "openai", f"Key {idx}", f"sk-concurrentkey{idx:04d}abcdef", master_key=mk
        )

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(add_one, range(10)))

    assert len(results) == 10
    stored = vault.VaultService.list_credentials(uid)
    assert len(stored) == 10


def test_aud03_startup_validation_fail_safe(monkeypatch: pytest.MonkeyPatch):
    from backend.app.main import validate_security_startup_config

    # Local dev mode passes without Google client ID
    monkeypatch.setenv("ROGERS_REQUIRE_AUTH", "false")
    monkeypatch.setenv("ROGERS_ENV", "development")
    monkeypatch.delenv("ROGERS_GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("VITE_GOOGLE_CLIENT_ID", raising=False)
    validate_security_startup_config()

    # Auth required without Google client ID fails fast
    monkeypatch.setenv("ROGERS_REQUIRE_AUTH", "true")
    with pytest.raises(RuntimeError, match="ROGERS_GOOGLE_CLIENT_ID"):
        validate_security_startup_config()

    # Production mode without ROGERS_COOKIE_SECURE=true fails fast
    monkeypatch.setenv("ROGERS_GOOGLE_CLIENT_ID", "cid.apps.googleusercontent.com")
    monkeypatch.setenv("ROGERS_ENV", "production")
    monkeypatch.setenv("ROGERS_COOKIE_SECURE", "false")
    with pytest.raises(RuntimeError, match="ROGERS_COOKIE_SECURE"):
        validate_security_startup_config()


@pytest.mark.asyncio
async def test_aud04_account_deletion_cleans_owned_artifacts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from backend.app import scaffolder
    from backend.app.routes import privacy as privacy_route
    from backend.app.delivery import service as delivery_service

    gen_dir = tmp_path / "generated_projects"
    dist_dir = tmp_path / "dist_packages"
    monkeypatch.setattr(scaffolder, "GENERATED_BASE_DIR", gen_dir)
    monkeypatch.setattr(privacy_route, "GENERATED_BASE_DIR", gen_dir)
    monkeypatch.setattr(delivery_service, "DIST_PACKAGES_DIR", dist_dir)
    monkeypatch.setattr(privacy_route, "DIST_PACKAGES_DIR", dist_dir)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        auth_a, cookies_a = await _sign_in_user(ac, "sub-clean-a", "ca@example.com", "Clean A")
        auth_b, cookies_b = await _sign_in_user(ac, "sub-clean-b", "cb@example.com", "Clean B")

        pa = (await ac.post("/api/projects", cookies=cookies_a, headers={"X-CSRF-Token": auth_a["csrf_token"]}, json={"name": "Same Name", "idea": "Idea A"})).json()
        pb = (await ac.post("/api/projects", cookies=cookies_b, headers={"X-CSRF-Token": auth_b["csrf_token"]}, json={"name": "Same Name", "idea": "Idea B"})).json()

        await ac.post(f"/api/projects/{pa['id']}/run-all", cookies=cookies_a, headers={"X-CSRF-Token": auth_a["csrf_token"]})
        await ac.post(f"/api/projects/{pa['id']}/scaffold", cookies=cookies_a, headers={"X-CSRF-Token": auth_a["csrf_token"]})
        await ac.post(f"/api/projects/{pb['id']}/run-all", cookies=cookies_b, headers={"X-CSRF-Token": auth_b["csrf_token"]})
        await ac.post(f"/api/projects/{pb['id']}/scaffold", cookies=cookies_b, headers={"X-CSRF-Token": auth_b["csrf_token"]})

        uid_a = auth_a["user"]["id"]
        uid_b = auth_b["user"]["id"]
        assert (gen_dir / "users" / uid_a).exists()
        assert (gen_dir / "users" / uid_b).exists()

        # Delete User A's account
        del_res = await ac.request(
            "DELETE",
            "/api/privacy/account",
            cookies=cookies_a,
            headers={"X-CSRF-Token": auth_a["csrf_token"]},
            json={"confirm": "DELETE", "delete_owned_projects": True},
        )
        assert del_res.status_code == 200
        assert not (gen_dir / "users" / uid_a).exists()
        # User B's workspace must remain untouched
        assert (gen_dir / "users" / uid_b).exists()
        ProjectStorage.delete(pb["id"])


def test_aud05_rate_limiter_bounded_and_proxy_aware(monkeypatch: pytest.MonkeyPatch):
    from starlette.requests import Request
    from backend.app.security.rate_limit import SlidingWindowRateLimiter, resolve_client_ip

    limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=60, max_buckets=10)
    for i in range(25):
        limiter.check(f"ip:{i}")
    assert limiter.bucket_count() <= 10

    def make_req(client_host: str, xff: str = "") -> Request:
        headers = [(b"x-forwarded-for", xff.encode())] if xff else []
        return Request({"type": "http", "client": (client_host, 12345), "headers": headers})

    # Untrusted direct client cannot spoof X-Forwarded-For
    monkeypatch.delenv("ROGERS_TRUSTED_PROXIES", raising=False)
    assert resolve_client_ip(make_req("203.0.113.9", "1.2.3.4")) == "203.0.113.9"

    # Trusted proxy header is respected
    monkeypatch.setenv("ROGERS_TRUSTED_PROXIES", "127.0.0.1")
    assert resolve_client_ip(make_req("127.0.0.1", "198.51.100.7, 127.0.0.1")) == "198.51.100.7"
