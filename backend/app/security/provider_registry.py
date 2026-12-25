"""Centralized, authoritative AI provider capability and verification registry."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional

AuthScheme = Literal["bearer", "header", "none"]
VerificationMethod = Literal["GET", "POST", "NONE"]


@dataclass(frozen=True)
class ProviderCapability:
    id: str
    display_name: str
    requires_account_id: bool = False
    verification_method: VerificationMethod = "GET"
    verification_url_template: Optional[str] = None
    auth_scheme: AuthScheme = "bearer"
    auth_header_name: str = "Authorization"
    extra_headers: Dict[str, str] = field(default_factory=dict)
    timeout_seconds: float = 10.0
    consumes_inference_usage: bool = False
    supports_live_verification: bool = True
    default_model: Optional[str] = None
    required_fields: List[str] = field(default_factory=lambda: ["api_key"])
    optional_fields: List[str] = field(default_factory=list)
    notes: str = ""


PROVIDER_REGISTRY: Dict[str, ProviderCapability] = {
    "openai": ProviderCapability(
        id="openai",
        display_name="OpenAI",
        verification_method="GET",
        verification_url_template="https://api.openai.com/v1/models",
        auth_scheme="bearer",
        default_model="gpt-4o-mini",
        required_fields=["api_key"],
        optional_fields=["organization_id", "project_id", "base_url"],
        notes="Lists available models without consuming inference tokens.",
    ),
    "gemini": ProviderCapability(
        id="gemini",
        display_name="Google Gemini",
        verification_method="GET",
        verification_url_template="https://generativelanguage.googleapis.com/v1beta/models",
        auth_scheme="header",
        auth_header_name="x-goog-api-key",
        default_model="gemini-2.5-flash",
        required_fields=["api_key"],
        optional_fields=["project_id"],
        notes="Non-generation model-list check via x-goog-api-key header.",
    ),
    "anthropic": ProviderCapability(
        id="anthropic",
        display_name="Anthropic",
        verification_method="GET",
        verification_url_template="https://api.anthropic.com/v1/models",
        auth_scheme="header",
        auth_header_name="x-api-key",
        extra_headers={"anthropic-version": "2023-06-01"},
        default_model="claude-3-5-haiku-latest",
        required_fields=["api_key"],
        optional_fields=["base_url"],
        notes="Lists available models via x-api-key header.",
    ),
    "huggingface": ProviderCapability(
        id="huggingface",
        display_name="Hugging Face",
        verification_method="GET",
        verification_url_template="https://huggingface.co/api/whoami-v2",
        auth_scheme="bearer",
        default_model="meta-llama/Meta-Llama-3-8B-Instruct",
        required_fields=["api_key"],
        optional_fields=["endpoint_url"],
        notes="Verifies token identity via whoami-v2.",
    ),
    "groq": ProviderCapability(
        id="groq",
        display_name="Groq",
        verification_method="GET",
        verification_url_template="https://api.groq.com/openai/v1/models",
        auth_scheme="bearer",
        default_model="llama-3.1-8b-instant",
        required_fields=["api_key"],
        optional_fields=[],
        notes="Non-generation model-list check via Bearer token.",
    ),
    "openrouter": ProviderCapability(
        id="openrouter",
        display_name="OpenRouter",
        verification_method="GET",
        verification_url_template="https://openrouter.ai/api/v1/auth/key",
        auth_scheme="bearer",
        default_model="openai/gpt-4o-mini",
        required_fields=["api_key"],
        optional_fields=["site_url", "app_name"],
        notes="Dedicated OpenRouter key-info verification endpoint.",
    ),
    "cloudflare": ProviderCapability(
        id="cloudflare",
        display_name="Cloudflare Workers AI",
        requires_account_id=True,
        verification_method="GET",
        verification_url_template="https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/models/search",
        auth_scheme="bearer",
        default_model="@cf/meta/llama-3.1-8b-instruct",
        required_fields=["api_key", "account_id"],
        optional_fields=["region"],
        notes="Non-generation Workers AI model-search check using Account ID + API token.",
    ),
    "other": ProviderCapability(
        id="other",
        display_name="Other Provider",
        verification_method="NONE",
        verification_url_template=None,
        auth_scheme="none",
        supports_live_verification=False,
        default_model=None,
        required_fields=["api_key"],
        optional_fields=["base_url", "endpoint_url", "organization_id"],
        notes="Generic encrypted storage only; no live verification endpoint.",
    ),
}


def get_provider_capability(provider_id: str) -> Optional[ProviderCapability]:
    return PROVIDER_REGISTRY.get(provider_id)


def list_provider_capabilities() -> List[Dict[str, object]]:
    return [
        {
            "id": cap.id,
            "display_name": cap.display_name,
            "requires_account_id": cap.requires_account_id,
            "supports_live_verification": cap.supports_live_verification,
            "consumes_inference_usage": cap.consumes_inference_usage,
            "default_model": cap.default_model,
            "required_fields": list(cap.required_fields),
            "optional_fields": list(cap.optional_fields),
        }
        for cap in PROVIDER_REGISTRY.values()
    ]
