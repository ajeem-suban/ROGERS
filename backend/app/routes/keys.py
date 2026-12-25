"""Authenticated per-user encrypted API key vault routes."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, status

from ..security.audit import log_security_event
from ..security.dependencies import get_current_user, verify_csrf
from ..security.models import (
    CredentialCreateRequest,
    CredentialMetadata,
    CredentialTestRequest,
    CredentialTestResponse,
    CredentialUpdateRequest,
    UserProfile,
)
from ..security.provider_registry import list_provider_capabilities
from ..security.provider_tester import (
    discover_provider_models,
    verify_provider_credential,
    verify_provider_model_response,
)
from ..security.vault import (
    VaultCryptoError,
    VaultNotFoundError,
    VaultService,
    VaultValidationError,
)

router = APIRouter(prefix="/api/keys", tags=["API Key Vault"])


@router.get("/providers")
async def get_supported_providers():
    """Returns the authoritative backend provider capability list."""
    return list_provider_capabilities()


@router.post("", response_model=CredentialMetadata, status_code=status.HTTP_201_CREATED)
async def add_credential(
    payload: CredentialCreateRequest,
    user: UserProfile = Depends(verify_csrf),
) -> CredentialMetadata:
    try:
        return VaultService.add_credential(
            user_id=user.id,
            provider=payload.provider,
            label=payload.label,
            raw_api_key=payload.api_key,
            account_id=payload.account_id,
            provider_fields=payload.provider_fields,
        )
    except VaultValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except VaultCryptoError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to encrypt credential.") from exc


@router.get("", response_model=List[CredentialMetadata])
async def list_credentials(
    user: UserProfile = Depends(get_current_user),
) -> List[CredentialMetadata]:
    return VaultService.list_credentials(user.id)


async def _run_single_credential_test(
    user_id: str,
    credential_id: str,
    *,
    verify_model: bool = False,
    model: Optional[str] = None,
) -> CredentialTestResponse:
    provider, api_key, account_id = VaultService.decrypt_credential_details(
        user_id, credential_id
    )
    try:
        if verify_model:
            result = await verify_provider_model_response(
                provider,
                api_key,
                model=model,
                account_id=account_id,
            )
        else:
            result = await verify_provider_credential(
                provider,
                api_key,
                account_id=account_id,
            )
    finally:
        api_key = ""
        account_id = None

    now = datetime.now(timezone.utc).isoformat()
    VaultService.record_test_timestamp(
        user_id,
        credential_id,
        now,
        verification_status=result.status,
        diagnostic_code=result.diagnostic_code,
        check_type=result.check_type,
        model_id=result.model_id,
        response_time_ms=result.response_time_ms,
        message=result.message,
    )
    log_security_event(
        "credential_tested",
        user_id=user_id,
        outcome=result.status,
        detail=f"Verified credential '{credential_id}' for '{provider}' ({result.diagnostic_code}).",
        metadata={
            "credential_id": credential_id,
            "provider": provider,
            "status": result.status,
            "diagnostic_code": result.diagnostic_code,
            "check_type": result.check_type,
            "response_time_ms": result.response_time_ms,
        },
    )
    return CredentialTestResponse(
        credential_id=credential_id,
        provider=provider,
        verification_status=result.status,
        diagnostic_code=result.diagnostic_code,
        check_type=result.check_type,
        model_id=result.model_id,
        response_time_ms=result.response_time_ms,
        valid_format=result.status == "accepted",
        message=result.message,
        tested_at=now,
    )


@router.post("/test-all", response_model=List[CredentialTestResponse])
async def test_all_credentials(
    payload: Optional[CredentialTestRequest] = Body(default=None),
    user: UserProfile = Depends(verify_csrf),
) -> List[CredentialTestResponse]:
    """Reuses the existing vault and credential verification service to test all saved connections."""
    verify_model = bool(payload.verify_model) if payload else False
    model = payload.model if payload else None
    creds = VaultService.list_credentials(user.id)
    results: List[CredentialTestResponse] = []
    for cred in creds:
        try:
            res = await _run_single_credential_test(
                user.id,
                cred.id,
                verify_model=verify_model,
                model=model,
            )
            results.append(res)
        except VaultNotFoundError:
            continue
        except VaultCryptoError:
            results.append(
                CredentialTestResponse(
                    credential_id=cred.id,
                    provider=cred.provider,
                    verification_status="unknown",
                    diagnostic_code="provider_error",
                    check_type="model" if verify_model else "auth",
                    valid_format=False,
                    message="Credential decryption failed during verification.",
                    tested_at=datetime.now(timezone.utc).isoformat(),
                )
            )
    return results


@router.get("/{credential_id}/models")
async def list_credential_models(
    credential_id: str,
    user: UserProfile = Depends(get_current_user),
):
    """Discovers live account-available models using an existing encrypted vault credential."""
    try:
        provider, api_key, account_id = VaultService.decrypt_credential_details(
            user.id, credential_id
        )
    except VaultNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Credential not found.") from exc
    except VaultCryptoError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to access credential.") from exc

    try:
        result = await discover_provider_models(
            provider,
            api_key,
            account_id=account_id,
        )
    finally:
        api_key = ""
        account_id = None

    return {
        "credential_id": credential_id,
        **result,
    }


@router.post("/{credential_id}/test", response_model=CredentialTestResponse)
async def test_credential(
    credential_id: str,
    payload: Optional[CredentialTestRequest] = Body(default=None),
    user: UserProfile = Depends(verify_csrf),
) -> CredentialTestResponse:
    try:
        return await _run_single_credential_test(
            user.id,
            credential_id,
            verify_model=bool(payload.verify_model) if payload else False,
            model=payload.model if payload else None,
        )
    except VaultNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Credential not found.") from exc
    except VaultCryptoError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Credential verification failed.") from exc


@router.patch("/{credential_id}", response_model=CredentialMetadata)
async def update_credential(
    credential_id: str,
    payload: CredentialUpdateRequest,
    user: UserProfile = Depends(verify_csrf),
) -> CredentialMetadata:
    if (
        payload.label is None
        and payload.api_key is None
        and payload.account_id is None
        and payload.provider_fields is None
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide a new label, api_key, account_id, and/or provider_fields to update.",
        )
    try:
        return VaultService.update_credential(
            user.id,
            credential_id,
            label=payload.label,
            raw_api_key=payload.api_key,
            account_id=payload.account_id,
            provider_fields=payload.provider_fields,
        )
    except VaultNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Credential not found.") from exc
    except VaultValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except VaultCryptoError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to update credential.") from exc


@router.delete("/{credential_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_credential(
    credential_id: str,
    user: UserProfile = Depends(verify_csrf),
):
    try:
        VaultService.delete_credential(user.id, credential_id)
    except VaultNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Credential not found.") from exc


@router.post("/rotate-dek")
async def rotate_dek(user: UserProfile = Depends(verify_csrf)):
    new_version = VaultService.rotate_user_dek(user.id)
    return {"status": "rotated", "key_version": new_version}
