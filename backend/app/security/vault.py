"""Per-user encrypted API key vault using AES-256-GCM envelope encryption.

Security properties:
- Isolated vault file per internal user_id: data/security/vaults/<user_id>.vault.json
- AES-256-GCM authenticated encryption via cryptography.hazmat.primitives.ciphers.aead.AESGCM
- Fresh 96-bit cryptographic nonce (os.urandom(12)) on every encryption operation
- Envelope encryption: unique 256-bit DEK per user vault, wrapped by the application Master Key
- Authenticated Associated Data (AAD) binds DEKs to user_id + key_version and
  credential ciphertexts to user_id + credential_id + provider + key_version,
  preventing cross-user or cross-record ciphertext substitution
- Windows DPAPI (CryptProtectData / CryptUnprotectData) protection for local Master Key
"""

from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes
import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .audit import log_security_event
from .json_store import (
    SECURITY_DATA_DIR,
    ensure_secure_dir,
    get_file_lock,
    read_json_dict,
    set_restrictive_permissions,
    write_json_dict,
)
from .models import CredentialMetadata, SupportedProvider
from .provider_registry import get_provider_capability

VAULTS_DIR = SECURITY_DATA_DIR / "vaults"
DPAPI_MASTER_KEY_FILE = SECURITY_DATA_DIR / ".master_key.dpapi"
FALLBACK_MASTER_KEY_FILE = SECURITY_DATA_DIR / ".master_key.bin"

_ACCOUNT_ID_RE = re.compile(r"^[A-Za-z0-9_\-]{8,128}$")
_PROVIDER_FIELD_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{1,40}$")
_MAX_PROVIDER_FIELDS = 10
_MAX_PROVIDER_FIELD_VALUE_LEN = 256
_MAX_VERIFICATION_HISTORY = 20


class VaultError(Exception):
    """Base error for vault operations (never contains secret values)."""


class VaultCryptoError(VaultError):
    """Raised when decryption, tag verification, or master key unsealing fails."""


class VaultNotFoundError(VaultError):
    """Raised when a requested credential does not exist for the owning user."""


class VaultValidationError(VaultError):
    """Raised when credential format or provider input is invalid."""


# ---------------------------------------------------------------------------
# Windows DPAPI helpers (zero-cost OS secret protection)
# ---------------------------------------------------------------------------

class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def _dpapi_protect(plaintext: bytes) -> bytes:
    if sys.platform != "win32":
        raise NotImplementedError("DPAPI is only available on Windows.")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    in_buf = ctypes.create_string_buffer(plaintext, len(plaintext))
    in_blob = _DATA_BLOB(len(plaintext), in_buf)
    out_blob = _DATA_BLOB()
    entropy_bytes = b"ROGERS-MASTER-KEY-V1"
    ent_buf = ctypes.create_string_buffer(entropy_bytes, len(entropy_bytes))
    ent_blob = _DATA_BLOB(len(entropy_bytes), ent_buf)

    if not crypt32.CryptProtectData(
        ctypes.byref(in_blob),
        "ROGERS Vault Master Key",
        ctypes.byref(ent_blob),
        None,
        None,
        0x01,  # CRYPTPROTECT_UI_FORBIDDEN
        ctypes.byref(out_blob),
    ):
        raise VaultCryptoError("Failed to seal Master Key using Windows DPAPI.")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _dpapi_unprotect(sealed: bytes) -> bytes:
    if sys.platform != "win32":
        raise NotImplementedError("DPAPI is only available on Windows.")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    in_buf = ctypes.create_string_buffer(sealed, len(sealed))
    in_blob = _DATA_BLOB(len(sealed), in_buf)
    out_blob = _DATA_BLOB()
    entropy_bytes = b"ROGERS-MASTER-KEY-V1"
    ent_buf = ctypes.create_string_buffer(entropy_bytes, len(entropy_bytes))
    ent_blob = _DATA_BLOB(len(entropy_bytes), ent_buf)

    if not crypt32.CryptUnprotectData(
        ctypes.byref(in_blob),
        None,
        ctypes.byref(ent_blob),
        None,
        None,
        0x01,  # CRYPTPROTECT_UI_FORBIDDEN
        ctypes.byref(out_blob),
    ):
        raise VaultCryptoError(
            "Failed to unseal Master Key with Windows DPAPI (wrong Windows user or corrupted key)."
        )
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


# ---------------------------------------------------------------------------
# Master Key resolution & rotation
# ---------------------------------------------------------------------------

def get_master_key() -> bytes:
    """Returns the 32-byte AES-256 Master Key (KEK).

    Priority:
    1. ROGERS_MASTER_KEY environment variable (base64-encoded 32 bytes)
    2. Windows DPAPI-sealed file at data/security/.master_key.dpapi
    3. Non-Windows fallback 0600 file at data/security/.master_key.bin
    """
    env_val = os.getenv("ROGERS_MASTER_KEY", "").strip()
    if env_val:
        try:
            key = base64.b64decode(env_val, validate=True)
        except Exception as exc:
            raise VaultCryptoError("ROGERS_MASTER_KEY is not valid base64.") from exc
        if len(key) != 32:
            raise VaultCryptoError("ROGERS_MASTER_KEY must decode to exactly 32 bytes.")
        return key

    ensure_secure_dir(SECURITY_DATA_DIR)

    if sys.platform == "win32":
        if DPAPI_MASTER_KEY_FILE.exists():
            sealed = DPAPI_MASTER_KEY_FILE.read_bytes()
            key = _dpapi_unprotect(sealed)
            if len(key) != 32:
                raise VaultCryptoError("Unsealed DPAPI Master Key has invalid length.")
            return key
        new_key = os.urandom(32)
        sealed = _dpapi_protect(new_key)
        DPAPI_MASTER_KEY_FILE.write_bytes(sealed)
        set_restrictive_permissions(DPAPI_MASTER_KEY_FILE)
        return new_key

    if FALLBACK_MASTER_KEY_FILE.exists():
        key = FALLBACK_MASTER_KEY_FILE.read_bytes()
        if len(key) != 32:
            raise VaultCryptoError("Stored Master Key file has invalid length.")
        return key
    new_key = os.urandom(32)
    FALLBACK_MASTER_KEY_FILE.write_bytes(new_key)
    set_restrictive_permissions(FALLBACK_MASTER_KEY_FILE)
    return new_key


def _b64e(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _b64d(encoded: str) -> bytes:
    return base64.b64decode(encoded.encode("ascii"), validate=True)


def _dek_aad(user_id: str, key_version: int) -> bytes:
    return f"rogers-dek:{user_id}:v{key_version}".encode("utf-8")


def _cred_aad(user_id: str, credential_id: str, provider: str, key_version: int) -> bytes:
    return f"rogers-cred:{user_id}:{credential_id}:{provider}:v{key_version}".encode("utf-8")


def mask_api_key(raw_key: str) -> str:
    stripped = raw_key.strip()
    if len(stripped) <= 8:
        return "••••••••"
    prefix = stripped[:4]
    suffix = stripped[-4:]
    return f"{prefix}••••••••{suffix}"


def validate_api_key_format(provider: SupportedProvider, raw_key: str) -> Tuple[bool, str]:
    cleaned = raw_key.strip()

    if not cleaned:
        return False, "API key cannot be empty."

    if len(cleaned) < 8:
        return False, "API key is too short."

    if len(cleaned) > 512:
        return False, "API key exceeds the maximum length."

    if any(ch.isspace() for ch in cleaned):
        return False, "API key must not contain whitespace."

    return True, "Credential format is acceptable for storage."


def validate_account_id(account_id: str) -> str:
    cleaned = account_id.strip()
    if not cleaned:
        raise VaultValidationError("Account ID cannot be empty.")
    if not _ACCOUNT_ID_RE.match(cleaned):
        raise VaultValidationError("Account ID format is invalid (expected 8-128 alphanumeric, '_' or '-' characters).")
    return cleaned


def validate_provider_fields(fields: Optional[Dict[str, str]]) -> Dict[str, str]:
    if not fields:
        return {}
    if len(fields) > _MAX_PROVIDER_FIELDS:
        raise VaultValidationError(f"At most {_MAX_PROVIDER_FIELDS} optional provider fields are allowed.")
    cleaned: Dict[str, str] = {}
    for raw_k, raw_v in fields.items():
        k = (raw_k or "").strip().lower()
        v = (raw_v or "").strip()
        if not k or not v:
            continue
        if not _PROVIDER_FIELD_KEY_RE.match(k):
            raise VaultValidationError(f"Invalid provider field name '{k}'. Use lowercase letters, digits, and underscores.")
        if len(v) > _MAX_PROVIDER_FIELD_VALUE_LEN:
            raise VaultValidationError(f"Provider field '{k}' exceeds maximum length of {_MAX_PROVIDER_FIELD_VALUE_LEN}.")
        cleaned[k] = v
    return cleaned


def _encode_secret_payload(
    provider: SupportedProvider,
    clean_key: str,
    account_id: Optional[str],
    provider_fields: Optional[Dict[str, str]] = None,
) -> bytes:
    clean_fields = provider_fields or {}
    if provider == "cloudflare":
        if not account_id:
            raise VaultValidationError("Cloudflare Workers AI requires an Account ID.")
        payload: Dict[str, object] = {
            "v": 1,
            "type": "cloudflare_workers_ai",
            "api_key": clean_key,
            "account_id": account_id,
        }
        if clean_fields:
            payload["fields"] = clean_fields
        return json.dumps(payload, separators=(",", ":")).encode("utf-8")
    if clean_fields:
        payload = {
            "v": 1,
            "type": "structured_credential",
            "api_key": clean_key,
            "fields": clean_fields,
        }
        return json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return clean_key.encode("utf-8")


def _decode_secret_payload(
    provider: str,
    plaintext: str,
) -> Tuple[str, Optional[str]]:
    api_key, account_id, _ = _decode_secret_payload_full(provider, plaintext)
    return api_key, account_id


def _decode_secret_payload_full(
    provider: str,
    plaintext: str,
) -> Tuple[str, Optional[str], Dict[str, str]]:
    if plaintext.startswith("{"):
        try:
            obj = json.loads(plaintext)
            if isinstance(obj, dict):
                cred_type = obj.get("type")
                if cred_type == "cloudflare_workers_ai":
                    raw_fields = obj.get("fields") if isinstance(obj.get("fields"), dict) else {}
                    return str(obj["api_key"]), str(obj["account_id"]), {str(k): str(v) for k, v in raw_fields.items()}
                if cred_type == "structured_credential":
                    raw_fields = obj.get("fields") if isinstance(obj.get("fields"), dict) else {}
                    return str(obj["api_key"]), None, {str(k): str(v) for k, v in raw_fields.items()}
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            if provider == "cloudflare":
                raise VaultCryptoError("Corrupted structured Cloudflare credential payload.") from exc
    return plaintext, None, {}


def _vault_path_for_user(user_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_\-]{8,64}", user_id):
        raise VaultValidationError("Invalid user identifier.")
    ensure_secure_dir(VAULTS_DIR)
    target = (VAULTS_DIR / f"{user_id}.vault.json").resolve()
    if not target.is_relative_to(VAULTS_DIR.resolve()):
        raise VaultValidationError("Vault path traversal blocked.")
    return target


def _unwrap_dek(vault_data: Dict, user_id: str, master_key: bytes) -> Tuple[bytes, int]:
    if vault_data.get("user_id") != user_id:
        raise VaultCryptoError("Vault user ownership mismatch.")
    key_version = int(vault_data.get("key_version", 1))
    wrapped = vault_data.get("wrapped_dek") or {}
    try:
        nonce = _b64d(wrapped["nonce"])
        ct = _b64d(wrapped["ciphertext"])
        aes = AESGCM(master_key)
        dek = aes.decrypt(nonce, ct, _dek_aad(user_id, key_version))
        if len(dek) != 32:
            raise VaultCryptoError("Invalid DEK length.")
        return dek, key_version
    except (KeyError, ValueError, InvalidTag) as exc:
        raise VaultCryptoError("Failed to unwrap vault DEK (authentication tag mismatch or wrong master key).") from exc


def _wrap_dek(dek: bytes, user_id: str, key_version: int, master_key: bytes) -> Dict[str, str]:
    nonce = os.urandom(12)
    aes = AESGCM(master_key)
    ct = aes.encrypt(nonce, dek, _dek_aad(user_id, key_version))
    return {"nonce": _b64e(nonce), "ciphertext": _b64e(ct)}


def _load_or_init_vault(user_id: str, master_key: bytes) -> Tuple[Dict, bytes, int]:
    vpath = _vault_path_for_user(user_id)
    if not vpath.exists():
        dek = os.urandom(32)
        key_version = 1
        now = datetime.now(timezone.utc).isoformat()
        vault_data = {
            "user_id": user_id,
            "key_version": key_version,
            "wrapped_dek": _wrap_dek(dek, user_id, key_version, master_key),
            "credentials": {},
            "created_at": now,
            "updated_at": now,
        }
        write_json_dict(vpath, vault_data, create_backup=False)
        return vault_data, dek, key_version

    vault_data = read_json_dict(vpath, allow_missing=False)
    dek, key_version = _unwrap_dek(vault_data, user_id, master_key)
    return vault_data, dek, key_version


class VaultService:
    """Manages isolated per-user encrypted API credential vaults."""

    @staticmethod
    def add_credential(
        user_id: str,
        provider: SupportedProvider,
        label: str,
        raw_api_key: str,
        *,
        account_id: Optional[str] = None,
        provider_fields: Optional[Dict[str, str]] = None,
        master_key: Optional[bytes] = None,
    ) -> CredentialMetadata:
        cap = get_provider_capability(provider)
        if not cap:
            raise VaultValidationError(f"Unsupported provider '{provider}'.")

        clean_label = label.strip()
        clean_key = raw_api_key.strip()
        if not clean_label:
            raise VaultValidationError("Credential label cannot be empty.")
        valid, msg = validate_api_key_format(provider, clean_key)
        if not valid:
            raise VaultValidationError(msg)

        clean_aid: Optional[str] = None
        if cap.requires_account_id:
            if account_id is None:
                raise VaultValidationError(f"{cap.display_name} requires an Account ID.")
            clean_aid = validate_account_id(account_id)
        elif account_id is not None and account_id.strip():
            raise VaultValidationError(f"Account ID is only supported for Cloudflare, not '{provider}'.")

        clean_fields = validate_provider_fields(provider_fields)
        secret_bytes = _encode_secret_payload(provider, clean_key, clean_aid, clean_fields)

        mk = master_key or get_master_key()
        vpath = _vault_path_for_user(user_id)
        with get_file_lock(vpath):
            vault_data, dek, key_version = _load_or_init_vault(user_id, mk)

            cred_id = str(uuid.uuid4())
            now = datetime.now(timezone.utc).isoformat()
            nonce = os.urandom(12)
            aes = AESGCM(dek)
            ct = aes.encrypt(
                nonce,
                secret_bytes,
                _cred_aad(user_id, cred_id, provider, key_version),
            )
            masked = mask_api_key(clean_key)

            record = {
                "id": cred_id,
                "provider": provider,
                "label": clean_label,
                "masked_key": masked,
                "has_account_id": bool(clean_aid),
                "provider_field_keys": sorted(clean_fields.keys()),
                "key_version": key_version,
                "nonce": _b64e(nonce),
                "ciphertext": _b64e(ct),
                "created_at": now,
                "updated_at": now,
                "last_tested_at": None,
                "verification_history": [],
            }
            vault_data.setdefault("credentials", {})[cred_id] = record
            vault_data["updated_at"] = now
            write_json_dict(vpath, vault_data)

        log_security_event(
            "credential_added",
            user_id=user_id,
            outcome="success",
            detail=f"Added encrypted credential for provider '{provider}'.",
            metadata={"credential_id": cred_id, "provider": provider},
        )

        return CredentialMetadata(
            id=cred_id,
            provider=provider,
            label=clean_label,
            masked_key=masked,
            has_account_id=bool(clean_aid),
            provider_field_keys=sorted(clean_fields.keys()),
            key_version=key_version,
            created_at=now,
            updated_at=now,
        )

    @staticmethod
    def list_credentials(user_id: str) -> List[CredentialMetadata]:
        vpath = _vault_path_for_user(user_id)
        if not vpath.exists():
            return []
        vault_data = read_json_dict(vpath, allow_missing=True)
        if not vault_data:
            return []
        if vault_data.get("user_id") != user_id:
            raise VaultCryptoError("Vault ownership mismatch.")

        items: List[CredentialMetadata] = []
        for cred in (vault_data.get("credentials") or {}).values():
            items.append(
                CredentialMetadata(
                    id=cred["id"],
                    provider=cred["provider"],
                    label=cred["label"],
                    masked_key=cred["masked_key"],
                    has_account_id=bool(cred.get("has_account_id", False)),
                    provider_field_keys=list(cred.get("provider_field_keys") or []),
                    key_version=int(cred.get("key_version", 1)),
                    created_at=cred["created_at"],
                    updated_at=cred["updated_at"],
                    last_tested_at=cred.get("last_tested_at"),
                    last_verification_status=cred.get("last_verification_status"),
                    last_diagnostic_code=cred.get("last_diagnostic_code"),
                    last_verification_message=cred.get("last_verification_message"),
                    last_verified_model=cred.get("last_verified_model"),
                    last_response_time_ms=cred.get("last_response_time_ms"),
                    verification_history=list(cred.get("verification_history") or []),
                )
            )
        return sorted(items, key=lambda c: c.created_at, reverse=True)

    @staticmethod
    def decrypt_credential_details(
        user_id: str,
        credential_id: str,
        *,
        master_key: Optional[bytes] = None,
    ) -> Tuple[SupportedProvider, str, Optional[str]]:
        """Decrypts a credential and optional structured Account ID ONLY for the owning user_id."""
        vpath = _vault_path_for_user(user_id)
        if not vpath.exists():
            raise VaultNotFoundError("Credential not found.")
        vault_data = read_json_dict(vpath, allow_missing=False)
        mk = master_key or get_master_key()
        dek, _ = _unwrap_dek(vault_data, user_id, mk)

        cred = (vault_data.get("credentials") or {}).get(credential_id)
        if not cred:
            raise VaultNotFoundError("Credential not found.")

        provider = cred["provider"]
        key_version = int(cred.get("key_version", 1))
        try:
            nonce = _b64d(cred["nonce"])
            ct = _b64d(cred["ciphertext"])
            aes = AESGCM(dek)
            plaintext_bytes = aes.decrypt(
                nonce,
                ct,
                _cred_aad(user_id, credential_id, provider, key_version),
            )
            api_key, account_id = _decode_secret_payload(
                provider, plaintext_bytes.decode("utf-8")
            )
            return provider, api_key, account_id
        except (KeyError, ValueError, InvalidTag) as exc:
            raise VaultCryptoError("Credential decryption failed (authentication tag mismatch).") from exc

    @staticmethod
    def decrypt_credential(
        user_id: str,
        credential_id: str,
        *,
        master_key: Optional[bytes] = None,
    ) -> Tuple[SupportedProvider, str]:
        """Decrypts a credential ONLY for the owning user_id. Never expose directly in GET endpoints."""
        provider, api_key, _ = VaultService.decrypt_credential_details(
            user_id, credential_id, master_key=master_key
        )
        return provider, api_key

    @staticmethod
    def record_test_timestamp(
        user_id: str,
        credential_id: str,
        tested_at: str,
        *,
        verification_status: Optional[str] = None,
        diagnostic_code: Optional[str] = None,
        check_type: str = "auth",
        model_id: Optional[str] = None,
        response_time_ms: Optional[int] = None,
        message: Optional[str] = None,
    ) -> None:
        vpath = _vault_path_for_user(user_id)
        with get_file_lock(vpath):
            if not vpath.exists():
                return
            vault_data = read_json_dict(vpath, allow_missing=False)
            cred = (vault_data.get("credentials") or {}).get(credential_id)
            if cred is not None:
                cred["last_tested_at"] = tested_at
                if verification_status is not None:
                    cred["last_verification_status"] = verification_status
                if diagnostic_code is not None:
                    cred["last_diagnostic_code"] = diagnostic_code
                if message is not None:
                    cred["last_verification_message"] = message[:400]
                if model_id is not None:
                    cred["last_verified_model"] = model_id
                if response_time_ms is not None:
                    cred["last_response_time_ms"] = int(response_time_ms)
                if verification_status is not None:
                    history = list(cred.get("verification_history") or [])
                    history.insert(
                        0,
                        {
                            "tested_at": tested_at,
                            "verification_status": verification_status,
                            "diagnostic_code": diagnostic_code or "provider_error",
                            "check_type": check_type,
                            "model_id": model_id,
                            "response_time_ms": int(response_time_ms) if response_time_ms is not None else None,
                            "message": (message or "")[:400],
                        },
                    )
                    cred["verification_history"] = history[:_MAX_VERIFICATION_HISTORY]
                vault_data["updated_at"] = tested_at
                write_json_dict(vpath, vault_data)

    @staticmethod
    def update_credential(
        user_id: str,
        credential_id: str,
        *,
        label: Optional[str] = None,
        raw_api_key: Optional[str] = None,
        account_id: Optional[str] = None,
        provider_fields: Optional[Dict[str, str]] = None,
        master_key: Optional[bytes] = None,
    ) -> CredentialMetadata:
        vpath = _vault_path_for_user(user_id)
        with get_file_lock(vpath):
            if not vpath.exists():
                raise VaultNotFoundError("Credential not found.")
            vault_data = read_json_dict(vpath, allow_missing=False)
            mk = master_key or get_master_key()
            dek, key_version = _unwrap_dek(vault_data, user_id, mk)

            cred = (vault_data.get("credentials") or {}).get(credential_id)
            if not cred:
                raise VaultNotFoundError("Credential not found.")

            provider = cred["provider"]
            if account_id is not None and provider != "cloudflare":
                raise VaultValidationError(f"Account ID is only supported for Cloudflare, not '{provider}'.")

            now = datetime.now(timezone.utc).isoformat()
            if label is not None:
                clean_label = label.strip()
                if not clean_label:
                    raise VaultValidationError("Credential label cannot be empty.")
                cred["label"] = clean_label

            if raw_api_key is not None or account_id is not None or provider_fields is not None:
                aes = AESGCM(dek)
                existing_pt = aes.decrypt(
                    _b64d(cred["nonce"]),
                    _b64d(cred["ciphertext"]),
                    _cred_aad(user_id, credential_id, provider, int(cred.get("key_version", key_version))),
                ).decode("utf-8")
                existing_key, existing_aid, existing_fields = _decode_secret_payload_full(provider, existing_pt)

                if raw_api_key is not None:
                    clean_key = raw_api_key.strip()
                    valid, msg = validate_api_key_format(provider, clean_key)
                    if not valid:
                        raise VaultValidationError(msg)
                else:
                    clean_key = existing_key

                if account_id is not None:
                    clean_aid: Optional[str] = validate_account_id(account_id)
                else:
                    clean_aid = existing_aid

                if provider_fields is not None:
                    clean_fields = validate_provider_fields(provider_fields)
                else:
                    clean_fields = existing_fields

                secret_bytes = _encode_secret_payload(provider, clean_key, clean_aid, clean_fields)
                nonce = os.urandom(12)
                ct = aes.encrypt(
                    nonce,
                    secret_bytes,
                    _cred_aad(user_id, credential_id, provider, key_version),
                )
                cred["nonce"] = _b64e(nonce)
                cred["ciphertext"] = _b64e(ct)
                cred["masked_key"] = mask_api_key(clean_key)
                cred["has_account_id"] = bool(clean_aid)
                cred["provider_field_keys"] = sorted(clean_fields.keys())
                cred["key_version"] = key_version

            cred["updated_at"] = now
            vault_data["updated_at"] = now
            write_json_dict(vpath, vault_data)

        log_security_event(
            "credential_updated",
            user_id=user_id,
            outcome="success",
            detail=f"Updated credential '{credential_id}'.",
            metadata={"credential_id": credential_id, "provider": cred["provider"]},
        )

        return CredentialMetadata(
            id=cred["id"],
            provider=cred["provider"],
            label=cred["label"],
            masked_key=cred["masked_key"],
            has_account_id=bool(cred.get("has_account_id", False)),
            provider_field_keys=list(cred.get("provider_field_keys") or []),
            key_version=int(cred.get("key_version", 1)),
            created_at=cred["created_at"],
            updated_at=cred["updated_at"],
            last_tested_at=cred.get("last_tested_at"),
            last_verification_status=cred.get("last_verification_status"),
            last_diagnostic_code=cred.get("last_diagnostic_code"),
            last_verification_message=cred.get("last_verification_message"),
            last_verified_model=cred.get("last_verified_model"),
            last_response_time_ms=cred.get("last_response_time_ms"),
            verification_history=list(cred.get("verification_history") or []),
        )

    @staticmethod
    def delete_credential(user_id: str, credential_id: str) -> None:
        vpath = _vault_path_for_user(user_id)
        with get_file_lock(vpath):
            if not vpath.exists():
                raise VaultNotFoundError("Credential not found.")
            vault_data = read_json_dict(vpath, allow_missing=False)
            if vault_data.get("user_id") != user_id:
                raise VaultCryptoError("Vault ownership mismatch.")

            creds = vault_data.get("credentials") or {}
            if credential_id not in creds:
                raise VaultNotFoundError("Credential not found.")

            provider = creds[credential_id].get("provider", "unknown")
            del creds[credential_id]
            vault_data["updated_at"] = datetime.now(timezone.utc).isoformat()
            write_json_dict(vpath, vault_data)

        log_security_event(
            "credential_deleted",
            user_id=user_id,
            outcome="success",
            detail=f"Deleted credential '{credential_id}'.",
            metadata={"credential_id": credential_id, "provider": provider},
        )

    @staticmethod
    def rotate_user_dek(user_id: str, *, master_key: Optional[bytes] = None) -> int:
        """Generates a fresh DEK for the user and re-encrypts all credentials with fresh nonces."""
        vpath = _vault_path_for_user(user_id)
        with get_file_lock(vpath):
            if not vpath.exists():
                return 0
            mk = master_key or get_master_key()
            vault_data = read_json_dict(vpath, allow_missing=False)
            old_dek, old_ver = _unwrap_dek(vault_data, user_id, mk)

            new_dek = os.urandom(32)
            new_ver = old_ver + 1
            old_aes = AESGCM(old_dek)
            new_aes = AESGCM(new_dek)
            now = datetime.now(timezone.utc).isoformat()

            for cred_id, cred in (vault_data.get("credentials") or {}).items():
                provider = cred["provider"]
                old_cred_ver = int(cred.get("key_version", old_ver))
                pt = old_aes.decrypt(
                    _b64d(cred["nonce"]),
                    _b64d(cred["ciphertext"]),
                    _cred_aad(user_id, cred_id, provider, old_cred_ver),
                )
                new_nonce = os.urandom(12)
                new_ct = new_aes.encrypt(
                    new_nonce,
                    pt,
                    _cred_aad(user_id, cred_id, provider, new_ver),
                )
                cred["nonce"] = _b64e(new_nonce)
                cred["ciphertext"] = _b64e(new_ct)
                cred["key_version"] = new_ver
                cred["updated_at"] = now

            vault_data["key_version"] = new_ver
            vault_data["wrapped_dek"] = _wrap_dek(new_dek, user_id, new_ver, mk)
            vault_data["updated_at"] = now
            write_json_dict(vpath, vault_data)

        log_security_event(
            "vault_dek_rotated",
            user_id=user_id,
            outcome="success",
            detail=f"Rotated vault DEK to version {new_ver}.",
        )
        return new_ver

    @staticmethod
    def rotate_master_key(old_master_key: bytes, new_master_key: bytes) -> int:
        """Re-wraps every user vault DEK from old_master_key to new_master_key."""
        if len(new_master_key) != 32:
            raise VaultValidationError("New master key must be 32 bytes.")
        ensure_secure_dir(VAULTS_DIR)
        rotated = 0
        for vpath in VAULTS_DIR.glob("*.vault.json"):
            vault_data = read_json_dict(vpath, allow_missing=False)
            uid = vault_data["user_id"]
            dek, ver = _unwrap_dek(vault_data, uid, old_master_key)
            vault_data["wrapped_dek"] = _wrap_dek(dek, uid, ver, new_master_key)
            vault_data["updated_at"] = datetime.now(timezone.utc).isoformat()
            write_json_dict(vpath, vault_data)
            rotated += 1
        return rotated

    @staticmethod
    def delete_user_vault(user_id: str) -> bool:
        vpath = _vault_path_for_user(user_id)
        deleted = False
        for candidate in (vpath, vpath.with_suffix(vpath.suffix + ".bak")):
            if candidate.exists():
                candidate.unlink()
                deleted = True
        return deleted
