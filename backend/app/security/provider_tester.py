"""Asynchronous provider credential verification service using httpx.

Classifies responses strictly into:
- 'accepted': Provider authenticated the credential for the verification endpoint.
- 'rejected': Provider explicitly indicated the credential is invalid/unauthenticated.
- 'unknown':  Network failure, timeout, HTTP 429, HTTP 5xx, ambiguous 403, or unsupported.

Never logs, returns, or embeds raw API keys or Account IDs in messages.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional
import re

import httpx

from .provider_registry import ProviderCapability, get_provider_capability

VerificationStatus = Literal["accepted", "rejected", "unknown"]

_SAFE_ACCOUNT_ID_RE = re.compile(r"^[A-Za-z0-9_\-]{8,128}$")


@dataclass(frozen=True)
class ProviderVerificationResult:
    status: VerificationStatus
    message: str


def _classify_response(cap: ProviderCapability, resp: httpx.Response) -> ProviderVerificationResult:
    code = resp.status_code

    if 200 <= code < 300:
        return ProviderVerificationResult(
            status="accepted",
            message=f"{cap.display_name} accepted the credential.",
        )

    if code == 401:
        return ProviderVerificationResult(
            status="rejected",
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
                message="Google Gemini rejected the API key as invalid.",
            )

    if code == 403:
        return ProviderVerificationResult(
            status="unknown",
            message=f"{cap.display_name} returned HTTP 403 (insufficient permissions or restricted access); validity inconclusive.",
        )

    if code == 429:
        return ProviderVerificationResult(
            status="unknown",
            message=f"{cap.display_name} rate-limited the verification request (HTTP 429); try again later.",
        )

    if 500 <= code < 600:
        return ProviderVerificationResult(
            status="unknown",
            message=f"{cap.display_name} service error (HTTP {code}); validity inconclusive.",
        )

    return ProviderVerificationResult(
        status="unknown",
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
            message=f"Unsupported provider '{provider_id}'.",
        )

    if not cap.supports_live_verification or not cap.verification_url_template or cap.verification_method == "NONE":
        return ProviderVerificationResult(
            status="unknown",
            message=f"{cap.display_name} does not have a live verification endpoint; credential is stored encrypted.",
        )

    url = cap.verification_url_template
    if cap.requires_account_id:
        clean_aid = (account_id or "").strip()
        if not clean_aid or not _SAFE_ACCOUNT_ID_RE.match(clean_aid):
            return ProviderVerificationResult(
                status="unknown",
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

    try:
        async with httpx.AsyncClient(**client_kwargs) as client:
            resp = await client.request(cap.verification_method, url, headers=headers)
        return _classify_response(cap, resp)
    except httpx.TimeoutException:
        return ProviderVerificationResult(
            status="unknown",
            message=f"{cap.display_name} verification timed out; credential remains safely stored.",
        )
    except httpx.RequestError:
        return ProviderVerificationResult(
            status="unknown",
            message=f"Unable to reach {cap.display_name} (network error); credential remains safely stored.",
        )
    except Exception:
        return ProviderVerificationResult(
            status="unknown",
            message=f"Unexpected error while verifying {cap.display_name}; validity inconclusive.",
        )
