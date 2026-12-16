"""Authenticated per-user encrypted API key vault routes."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status

from ..security.audit import log_security_event
from ..security.dependencies import get_current_user, verify_csrf
from ..security.models import (
    CredentialCreateRequest,
    CredentialMetadata,
    CredentialTestResponse,
    CredentialUpdateRequest,
    UserProfile,
)
from ..security.provider_registry import list_provider_capabilities
from ..security.provider_tester import verify_provider_credential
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


@router.post("/{credential_id}/test", response_model=CredentialTestResponse)
async def test_credential(
    credential_id: str,
    user: UserProfile = Depends(verify_csrf),
) -> CredentialTestResponse:
    try:
        provider, api_key, account_id = VaultService.decrypt_credential_details(
            user.id, credential_id
        )
    except VaultNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Credential not found.") from exc
    except VaultCryptoError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Credential verification failed.") from exc

    try:
        result = await verify_provider_credential(
            provider,
            api_key,
            account_id=account_id,
        )
    finally:
        api_key = ""
        account_id = None

    now = datetime.now(timezone.utc).isoformat()
    VaultService.record_test_timestamp(user.id, credential_id, now)
    log_security_event(
        "credential_tested",
        user_id=user.id,
        outcome=result.status,
        detail=f"Verified credential '{credential_id}' for '{provider}' ({result.status}).",
        metadata={"credential_id": credential_id, "provider": provider, "status": result.status},
    )
    return CredentialTestResponse(
        credential_id=credential_id,
        provider=provider,
        verification_status=result.status,
        valid_format=result.status == "accepted",
        message=result.message,
        tested_at=now,
    )


@router.patch("/{credential_id}", response_model=CredentialMetadata)
async def update_credential(
    credential_id: str,
    payload: CredentialUpdateRequest,
    user: UserProfile = Depends(verify_csrf),
) -> CredentialMetadata:
    if payload.label is None and payload.api_key is None and payload.account_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide a new label, api_key, and/or account_id to update.",
        )
    try:
        return VaultService.update_credential(
            user.id,
            credential_id,
            label=payload.label,
            raw_api_key=payload.api_key,
            account_id=payload.account_id,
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
