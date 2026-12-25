"""Regression tests for Cloudflare parsing, diagnostic preservation, and live model discovery.

All tests use mocked HTTP responses and fake tokens — never real API keys.
"""

from __future__ import annotations

import json
from unittest.mock import patch

import httpx
import pytest

from backend.app.providers.cloudflare_provider import CloudflareProvider
from backend.app.providers.gemini_provider import GeminiProvider
from backend.app.providers.groq_provider import GroqProvider
from backend.app.providers.openrouter_provider import OpenRouterProvider
from backend.app.security.provider_tester import (
    _sanitize_diagnostic,
    discover_provider_models,
    verify_provider_model_response,
)


def _mock_post_response(status_code: int, payload: dict):
    class FakeResp:
        def __init__(self):
            self.status_code = status_code
            self.text = json.dumps(payload)

        def json(self):
            return payload

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, *args, **kwargs):
            return FakeResp()

    return FakeClient


@pytest.mark.asyncio
async def test_cloudflare_dict_response_parsing():
    provider = CloudflareProvider(
        api_key="cf-fake-token",
        account_id="fake-account-id",
        model="@cf/meta/llama-3.1-8b-instruct",
    )
    payload = {
        "result": {
            "response": {"ok": True},
            "choices": [{"message": {"content": '{"ok": false}'}}],
        },
        "success": True,
        "errors": [],
    }
    with patch("backend.app.providers.cloudflare_provider.httpx.AsyncClient", _mock_post_response(200, payload)):
        data = await provider._chat_json("sys", "user")
    assert data == {"ok": True}


@pytest.mark.asyncio
async def test_cloudflare_json_string_response_parsing():
    provider = CloudflareProvider(
        api_key="cf-fake-token",
        account_id="fake-account-id",
        model="@cf/meta/llama-3.1-8b-instruct",
    )
    payload = {
        "result": {
            "response": '{"ok": true, "mode": "string"}',
        },
        "success": True,
    }
    with patch("backend.app.providers.cloudflare_provider.httpx.AsyncClient", _mock_post_response(200, payload)):
        data = await provider._chat_json("sys", "user")
    assert data == {"ok": True, "mode": "string"}


@pytest.mark.asyncio
async def test_cloudflare_choices_fallback():
    provider = CloudflareProvider(
        api_key="cf-fake-token",
        account_id="fake-account-id",
        model="@cf/meta/llama-3.1-8b-instruct",
    )
    payload = {
        "result": {
            "response": "",
            "choices": [{"message": {"content": '{"ok": true, "source": "choices"}'}}],
        },
        "success": True,
    }
    with patch("backend.app.providers.cloudflare_provider.httpx.AsyncClient", _mock_post_response(200, payload)):
        data = await provider._chat_json("sys", "user")
    assert data == {"ok": True, "source": "choices"}


@pytest.mark.asyncio
async def test_cloudflare_invalid_and_empty_responses():
    provider = CloudflareProvider(
        api_key="cf-fake-token",
        account_id="fake-account-id",
        model="@cf/meta/llama-3.1-8b-instruct",
    )
    bad_payloads = [
        {"result": None},
        {"result": {"response": {}}},
        {"result": {"response": ""}},
        {"result": {"response": "not valid json"}},
        {"result": {"response": 12345}},
    ]
    for bad in bad_payloads:
        with patch("backend.app.providers.cloudflare_provider.httpx.AsyncClient", _mock_post_response(200, bad)):
            with pytest.raises(RuntimeError):
                await provider._chat_json("sys", "user")


@pytest.mark.asyncio
async def test_sanitized_upstream_error_preservation_for_groq_and_gemini():
    class FakeAdapter:
        def __init__(self, error_msg: str):
            self._error_msg = error_msg

        async def check_capability(self):
            return {"ok": False, "error": self._error_msg}

    groq_err = (
        'Groq API error (404): {"error":{"message":"The model `llama-3.1-8b-instant` '
        'does not exist or you do not have access to it.","type":"invalid_request_error","code":"model_not_found"}}'
    )
    gemini_err = (
        'Gemini API error (404): {"error":{"code":404,"message":"This model models/gemini-2.5-flash '
        'is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite '
        'for the latest features and improvements.","status":"NOT_FOUND"}}'
    )

    with patch("backend.app.providers.resolver._instantiate_cloud_provider") as mock_factory:
        mock_factory.return_value = FakeAdapter(groq_err)
        res = await verify_provider_model_response("groq", "gsk_fake_secret_token_9999", model="llama-3.1-8b-instant")
        assert res.diagnostic_code == "model_unavailable"
        assert "does not exist or you do not have access to it" in res.message
        assert "gsk_fake_secret_token_9999" not in res.message

        mock_factory.return_value = FakeAdapter(gemini_err)
        res = await verify_provider_model_response("gemini", "AIzaFakeSecretKey999999", model="gemini-2.5-flash")
        assert res.diagnostic_code == "model_unavailable"
        assert "models/gemini-3.5-flash-lite" in res.message
        assert "AIzaFakeSecretKey999999" not in res.message


def test_secret_sanitization_redacts_headers_and_tokens():
    leaked = (
        "Authorization: Bearer gsk_supersecret12345 "
        "x-goog-api-key: AIzaSuperSecret67890 "
        "raw=custom_token_value_1234"
    )
    cleaned = _sanitize_diagnostic(leaked, api_key="custom_token_value_1234")
    assert "gsk_supersecret12345" not in cleaned
    assert "AIzaSuperSecret67890" not in cleaned
    assert "custom_token_value_1234" not in cleaned
    assert "[REDACTED]" in cleaned


@pytest.mark.asyncio
async def test_groq_model_discovery_and_error_handling():
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://api.groq.com/openai/v1/models"
        return httpx.Response(
            200,
            json={
                "data": [
                    {"id": "openai/gpt-oss-20b"},
                    {"id": "qwen/qwen3.8-27b"},
                    {"id": "whisper-large-v3"},
                    {"id": "meta-llama/llama-prompt-guard-2-22m"},
                ]
            },
        )

    transport = httpx.MockTransport(handler)
    models = await GroqProvider(api_key="gsk_fake").list_models(transport=transport)
    assert models == ["openai/gpt-oss-20b", "qwen/qwen3.8-27b"]
    assert "whisper-large-v3" not in models

    # Graceful failure & empty list handling via discover_provider_models
    err_transport = httpx.MockTransport(lambda req: httpx.Response(500, text="server error"))
    err_res = await discover_provider_models("groq", "gsk_fake", transport=err_transport)
    assert err_res["supported"] is True
    assert err_res["models"] == []
    assert err_res["error"] is not None

    empty_transport = httpx.MockTransport(lambda req: httpx.Response(200, json={"data": []}))
    empty_res = await discover_provider_models("groq", "gsk_fake", transport=empty_transport)
    assert empty_res["models"] == []
    assert empty_res["error"] is not None


@pytest.mark.asyncio
async def test_gemini_model_discovery_filters_generate_content():
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://generativelanguage.googleapis.com/v1beta/models"
        return httpx.Response(
            200,
            json={
                "models": [
                    {
                        "name": "models/gemini-3-flash-preview",
                        "supportedGenerationMethods": ["generateContent", "countTokens"],
                    },
                    {
                        "name": "models/text-embedding-004",
                        "supportedGenerationMethods": ["embedContent"],
                    },
                    {
                        "name": "models/gemini-flash-latest",
                        "supportedGenerationMethods": ["generateContent"],
                    },
                ]
            },
        )

    transport = httpx.MockTransport(handler)
    models = await GeminiProvider(api_key="AIzaFake").list_models(transport=transport)
    assert models == ["gemini-3-flash-preview", "gemini-flash-latest"]
    assert "text-embedding-004" not in models


@pytest.mark.asyncio
async def test_selected_model_passed_without_silent_substitution():
    seen = {}

    class FakeAdapter:
        async def check_capability(self):
            return {"ok": True}

    def fake_factory(provider_id, api_key, model=None, account_id=None):
        seen["provider_id"] = provider_id
        seen["model"] = model
        return FakeAdapter()

    with patch("backend.app.providers.resolver._instantiate_cloud_provider", side_effect=fake_factory):
        res = await verify_provider_model_response("groq", "gsk_fake", model="openai/gpt-oss-20b")
    assert res.status == "accepted"
    assert res.model_id == "openai/gpt-oss-20b"
    assert seen == {"provider_id": "groq", "model": "openai/gpt-oss-20b"}


def test_openrouter_provider_unchanged():
    p = OpenRouterProvider(api_key="or-fake-key")
    assert p.provider_id == "openrouter"
    assert p.model == "openai/gpt-4o-mini"
    assert p.endpoint == "https://openrouter.ai/api/v1/chat/completions"
    assert p.extra_headers.get("X-Title") == "ROGERS Multi-AI Orchestrator"
