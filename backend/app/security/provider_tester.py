"""Asynchronous provider credential verification service using httpx and existing adapters.

Classifies responses strictly into:
- 'accepted': Provider authenticated the credential (or returned a live model response).
- 'rejected': Provider explicitly indicated the credential is invalid/unauthenticated.
- 'unknown':  Network failure, timeout, HTTP 429, HTTP 5xx, ambiguous 403, or unsupported.

Also provides fine-grained diagnostic codes:
- 'authentication_successful'
- 'model_response_successful'
- 'invalid_credentials'
- 'quota_exceeded'
- 'model_unavailable'
- 'network_failure'
- 'provider_error'
- 'unsupported'

Never logs, returns, or embeds raw API keys or Account IDs in messages.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
import time
from typing import Literal, Optional

import httpx

from .models import VerificationDiagnostic
from .provider_registry import ProviderCapability, get_provider_capability

VerificationStatus = Literal["accepted", "rejected", "unknown"]

_SAFE_ACCOUNT_ID_RE = re.compile(r"^[A-Za-z0-9_\-]{8,128}$")


@dataclass(frozen=True)
class ProviderVerificationResult:
    status: VerificationStatus
    message: str
    diagnostic_code: VerificationDiagnostic = "provider_error"
    check_type: Literal["auth", "model"] = "auth"
    model_id: Optional[str] = None
    response_time_ms: Optional[int] = None


def _sanitize_diagnostic(
    text: str,
    api_key: str = "",
    account_id: Optional[str] = None,
) -> str:
    cleaned = (text or "").strip()
    if api_key and len(api_key) >= 4:
        cleaned = cleaned.replace(api_key, "[REDACTED]")
    if account_id and len(account_id) >= 4:
        cleaned = cleaned.replace(account_id, "[REDACTED]")
    cleaned = re.sub(r"(?i)(authorization\s*[:=]\s*bearer\s+)[A-Za-z0-9._\-+/=]+", r"\1[REDACTED]", cleaned)
    cleaned = re.sub(r"(?i)(x-(?:goog-)?api-key\s*[:=]\s*)[A-Za-z0-9._\-+/=]+", r"\1[REDACTED]", cleaned)
    cleaned = re.sub(r"sk-[A-Za-z0-9_\-]{8,}", "[REDACTED]", cleaned)
    cleaned = re.sub(r"gsk_[A-Za-z0-9_\-]{8,}", "[REDACTED]", cleaned)
    cleaned = re.sub(r"AIza[A-Za-z0-9_\-]{8,}", "[REDACTED]", cleaned)
    cleaned = re.sub(r"hf_[A-Za-z0-9_\-]{8,}", "[REDACTED]", cleaned)
    return cleaned[:480]


def _extract_upstream_message(safe_msg: str) -> str:
    """Extracts a concise readable message from JSON error bodies if present."""
    if not safe_msg:
        return ""
    stripped = safe_msg.strip()
    if stripped.startswith("{") or "{" in stripped:
        import json as _json
        json_start = stripped.find("{")
        try:
            parsed = _json.loads(stripped[json_start:])
            if isinstance(parsed, dict):
                err = parsed.get("error")
                if isinstance(err, dict) and err.get("message"):
                    return str(err["message"]).strip()[:400]
                if isinstance(err, str) and err.strip():
                    return err.strip()[:400]
                if parsed.get("message"):
                    return str(parsed["message"]).strip()[:400]
        except Exception:
            pass
    return stripped[:400]


def _classify_error_text(
    display_name: str,
    raw_error: str,
    *,
    api_key: str = "",
    account_id: Optional[str] = None,
    model_id: Optional[str] = None,
    elapsed_ms: Optional[int] = None,
) -> ProviderVerificationResult:
    lower = (raw_error or "").lower()
    safe_msg = _sanitize_diagnostic(raw_error, api_key=api_key, account_id=account_id)
    detail = _extract_upstream_message(safe_msg)
    suffix = f" Details: {detail}" if detail else ""

    if any(tok in lower for tok in ("401", "unauthorized", "invalid api key", "api_key_invalid", "invalid_api_key", "authentication_error")):
        return ProviderVerificationResult(
            status="rejected",
            diagnostic_code="invalid_credentials",
            check_type="model",
            model_id=model_id,
            response_time_ms=elapsed_ms,
            message=f"{display_name} rejected the credentials as invalid.{suffix}",
        )

    if any(tok in lower for tok in ("429", "quota", "rate limit", "rate_limit", "insufficient_quota", "billing", "credits")):
        return ProviderVerificationResult(
            status="unknown",
            diagnostic_code="quota_exceeded",
            check_type="model",
            model_id=model_id,
            response_time_ms=elapsed_ms,
            message=f"{display_name} quota exceeded or rate limit reached.{suffix}",
        )

    if any(tok in lower for tok in ("404", "model_not_found", "does not exist", "not found", "unsupported model", "no such model", "not installed", "no longer available")):
        target = f" '{model_id}'" if model_id else ""
        return ProviderVerificationResult(
            status="unknown",
            diagnostic_code="model_unavailable",
            check_type="model",
            model_id=model_id,
            response_time_ms=elapsed_ms,
            message=f"{display_name} model{target} is unavailable or not accessible.{suffix}",
        )

    if any(tok in lower for tok in ("timed out", "timeout", "connecterror", "connection", "network", "name or service not known", "dns", "failed to connect")):
        return ProviderVerificationResult(
            status="unknown",
            diagnostic_code="network_failure",
            check_type="model",
            model_id=model_id,
            response_time_ms=elapsed_ms,
            message=f"Network failure while contacting {display_name}.{suffix}",
        )

    return ProviderVerificationResult(
        status="unknown",
        diagnostic_code="provider_error",
        check_type="model",
        model_id=model_id,
        response_time_ms=elapsed_ms,
        message=f"{display_name} model verification failed: {detail or 'unknown error'}",
    )


def _classify_response(
    cap: ProviderCapability,
    resp: httpx.Response,
    elapsed_ms: Optional[int] = None,
) -> ProviderVerificationResult:
    code = resp.status_code

    if 200 <= code < 300:
        return ProviderVerificationResult(
            status="accepted",
            diagnostic_code="authentication_successful",
            check_type="auth",
            response_time_ms=elapsed_ms,
            message=f"{cap.display_name} accepted the credential (authentication successful).",
        )

    if code == 401:
        return ProviderVerificationResult(
            status="rejected",
            diagnostic_code="invalid_credentials",
            check_type="auth",
            response_time_ms=elapsed_ms,
            message=f"{cap.display_name} rejected the credential (HTTP 401 Unauthorized).",
        )

    # Gemini returns 400 with API_KEY_INVALID for invalid API keys
    if cap.id == "gemini" and code == 400:
        try:
            body_text = resp.text.lower()
        except Exception:
            body_text = ""
        if "api_key_invalid" in body_text or "api key not valid" in body_text:
            return ProviderVerificationResult(
                status="rejected",
                diagnostic_code="invalid_credentials",
                check_type="auth",
                response_time_ms=elapsed_ms,
                message="Google Gemini rejected the API key as invalid.",
            )

    if code == 403:
        return ProviderVerificationResult(
            status="unknown",
            diagnostic_code="provider_error",
            check_type="auth",
            response_time_ms=elapsed_ms,
            message=f"{cap.display_name} returned HTTP 403 (insufficient permissions or restricted access); validity inconclusive.",
        )

    if code == 404:
        return ProviderVerificationResult(
            status="unknown",
            diagnostic_code="model_unavailable",
            check_type="auth",
            response_time_ms=elapsed_ms,
            message=f"{cap.display_name} verification endpoint or resource not found (HTTP 404).",
        )

    if code == 429:
        return ProviderVerificationResult(
            status="unknown",
            diagnostic_code="quota_exceeded",
            check_type="auth",
            response_time_ms=elapsed_ms,
            message=f"{cap.display_name} rate-limited or quota exceeded (HTTP 429); try again later.",
        )

    if 500 <= code < 600:
        return ProviderVerificationResult(
            status="unknown",
            diagnostic_code="provider_error",
            check_type="auth",
            response_time_ms=elapsed_ms,
            message=f"{cap.display_name} service error (HTTP {code}); validity inconclusive.",
        )

    return ProviderVerificationResult(
        status="unknown",
        diagnostic_code="provider_error",
        check_type="auth",
        response_time_ms=elapsed_ms,
        message=f"{cap.display_name} returned an unexpected status (HTTP {code}); validity inconclusive.",
    )


async def verify_provider_credential(
    provider_id: str,
    api_key: str,
    *,
    account_id: Optional[str] = None,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> ProviderVerificationResult:
    cap = get_provider_capability(provider_id)
    if not cap:
        return ProviderVerificationResult(
            status="unknown",
            diagnostic_code="unsupported",
            check_type="auth",
            message=f"Unsupported provider '{provider_id}'.",
        )

    if not cap.supports_live_verification or not cap.verification_url_template or cap.verification_method == "NONE":
        return ProviderVerificationResult(
            status="unknown",
            diagnostic_code="unsupported",
            check_type="auth",
            message=f"{cap.display_name} does not have a live verification endpoint; credential is stored encrypted.",
        )

    url = cap.verification_url_template
    if cap.requires_account_id:
        clean_aid = (account_id or "").strip()
        if not clean_aid or not _SAFE_ACCOUNT_ID_RE.match(clean_aid):
            return ProviderVerificationResult(
                status="unknown",
                diagnostic_code="invalid_credentials",
                check_type="auth",
                message=f"{cap.display_name} requires a valid Account ID for verification.",
            )
        url = url.format(account_id=clean_aid)

    headers = dict(cap.extra_headers)
    if cap.auth_scheme == "bearer":
        headers[cap.auth_header_name] = f"Bearer {api_key}"
    elif cap.auth_scheme == "header":
        headers[cap.auth_header_name] = api_key

    client_kwargs: dict = {"timeout": cap.timeout_seconds}
    if transport is not None:
        client_kwargs["transport"] = transport

    start = time.monotonic()
    try:
        async with httpx.AsyncClient(**client_kwargs) as client:
            resp = await client.request(cap.verification_method, url, headers=headers)
        elapsed_ms = int((time.monotonic() - start) * 1000)
        return _classify_response(cap, resp, elapsed_ms=elapsed_ms)
    except httpx.TimeoutException:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        return ProviderVerificationResult(
            status="unknown",
            diagnostic_code="network_failure",
            check_type="auth",
            response_time_ms=elapsed_ms,
            message=f"{cap.display_name} verification timed out; credential remains safely stored.",
        )
    except httpx.RequestError:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        return ProviderVerificationResult(
            status="unknown",
            diagnostic_code="network_failure",
            check_type="auth",
            response_time_ms=elapsed_ms,
            message=f"Unable to reach {cap.display_name} (network error); credential remains safely stored.",
        )
    except Exception:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        return ProviderVerificationResult(
            status="unknown",
            diagnostic_code="provider_error",
            check_type="auth",
            response_time_ms=elapsed_ms,
            message=f"Unexpected error while verifying {cap.display_name}; validity inconclusive.",
        )


async def verify_provider_model_response(
    provider_id: str,
    api_key: str,
    *,
    model: Optional[str] = None,
    account_id: Optional[str] = None,
) -> ProviderVerificationResult:
    """Runs a real minimal model response check using the existing provider adapter."""
    cap = get_provider_capability(provider_id)
    if not cap:
        return ProviderVerificationResult(
            status="unknown",
            diagnostic_code="unsupported",
            check_type="model",
            message=f"Unsupported provider '{provider_id}'.",
        )

    if not cap.supports_live_verification or provider_id == "other":
        return ProviderVerificationResult(
            status="unknown",
            diagnostic_code="unsupported",
            check_type="model",
            message=f"{cap.display_name} does not support automated live model verification.",
        )

    target_model = (model or "").strip() or cap.default_model
    if not target_model:
        return ProviderVerificationResult(
            status="unknown",
            diagnostic_code="model_unavailable",
            check_type="model",
            message=f"No model specified for {cap.display_name} verification.",
        )

    # Reuse the existing cloud provider factory from providers.resolver
    from ..providers.resolver import _instantiate_cloud_provider

    start = time.monotonic()
    try:
        adapter = _instantiate_cloud_provider(
            provider_id,
            api_key,
            model=target_model,
            account_id=account_id,
        )
        result = await adapter.check_capability()
        elapsed_ms = int((time.monotonic() - start) * 1000)
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        return _classify_error_text(
            cap.display_name,
            str(exc),
            api_key=api_key,
            account_id=account_id,
            model_id=target_model,
            elapsed_ms=elapsed_ms,
        )

    if result.get("ok"):
        return ProviderVerificationResult(
            status="accepted",
            diagnostic_code="model_response_successful",
            check_type="model",
            model_id=target_model,
            response_time_ms=elapsed_ms,
            message=f"{cap.display_name} model '{target_model}' returned a valid response ({elapsed_ms} ms).",
        )

    err_text = str(result.get("error") or "Model capability check failed.")
    return _classify_error_text(
        cap.display_name,
        err_text,
        api_key=api_key,
        account_id=account_id,
        model_id=target_model,
        elapsed_ms=elapsed_ms,
    )


async def discover_provider_models(
    provider_id: str,
    api_key: str,
    *,
    account_id: Optional[str] = None,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> Dict[str, object]:
    """Discovers live account-available models for supported providers without exposing secrets."""
    pid = (provider_id or "").strip().lower()
    cap = get_provider_capability(pid)
    if not cap:
        return {
            "provider": pid,
            "supported": False,
            "models": [],
            "default_model": None,
            "error": f"Unsupported provider '{pid}'.",
        }

    try:
        if pid == "groq":
            from ..providers.groq_provider import GroqProvider
            models = await GroqProvider(api_key=api_key).list_models(transport=transport)
            return {
                "provider": pid,
                "supported": True,
                "models": models,
                "default_model": cap.default_model,
                "error": None if models else "No compatible chat models were returned for this Groq account.",
            }
        if pid == "gemini":
            from ..providers.gemini_provider import GeminiProvider
            models = await GeminiProvider(api_key=api_key).list_models(transport=transport)
            return {
                "provider": pid,
                "supported": True,
                "models": models,
                "default_model": cap.default_model,
                "error": None if models else "No generateContent-capable models were returned for this Gemini account.",
            }
    except httpx.TimeoutException:
        return {
            "provider": pid,
            "supported": True,
            "models": [],
            "default_model": cap.default_model,
            "error": f"{cap.display_name} model discovery timed out.",
        }
    except httpx.RequestError:
        return {
            "provider": pid,
            "supported": True,
            "models": [],
            "default_model": cap.default_model,
            "error": f"Network failure while discovering {cap.display_name} models.",
        }
    except Exception as exc:
        safe = _extract_upstream_message(_sanitize_diagnostic(str(exc), api_key=api_key, account_id=account_id))
        return {
            "provider": pid,
            "supported": True,
            "models": [],
            "default_model": cap.default_model,
            "error": f"Failed to discover {cap.display_name} models: {safe or 'unknown error'}",
        }

    return {
        "provider": pid,
        "supported": False,
        "models": [cap.default_model] if cap.default_model else [],
        "default_model": cap.default_model,
        "error": None,
    }
