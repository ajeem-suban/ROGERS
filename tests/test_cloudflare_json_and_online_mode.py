"""Regression tests for Cloudflare JSON parsing/retries and Online Mode no-Ollama guarantee."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from backend.app.ai.communication_manager import (
    OperatingModeViolationError,
    ROGERSAICommunicationManager,
)
from backend.app.ai.models import AITeamConfig, RoleAssignment
from backend.app.providers.cloudflare_provider import CloudflareProvider
from backend.app.providers.ollama_provider import extract_json_object


def _sequence_client(responses, captured_payloads=None):
    idx = {"n": 0}

    class FakeResp:
        def __init__(self, status_code: int, body):
            self.status_code = status_code
            self.text = json.dumps(body) if isinstance(body, (dict, list)) else str(body)
            self._body = body

        def json(self):
            if isinstance(self._body, Exception):
                raise self._body
            return self._body

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            if captured_payloads is not None:
                captured_payloads.append(json)
            i = min(idx["n"], len(responses) - 1)
            idx["n"] += 1
            sc, body = responses[i]
            return FakeResp(sc, body)

    return FakeClient


def test_extract_json_object_handles_prose_and_trailing_commas():
    prose_wrapped = (
        "Here is the research output:\n"
        "```json\n"
        '{"summary": "ok", "items": ["a", "b",],}\n'
        "```\n"
        "Hope this helps!"
    )
    assert extract_json_object(prose_wrapped) == {"summary": "ok", "items": ["a", "b"]}

    bare_prose = 'Sure! {"ok": true, "count": 2} Done.'
    assert extract_json_object(bare_prose) == {"ok": True, "count": 2}


def test_extract_json_object_rejects_empty_and_incomplete_json():
    with pytest.raises(ValueError):
        extract_json_object("   ")
    with pytest.raises(ValueError):
        extract_json_object('{"summary": "truncated')


@pytest.mark.asyncio
async def test_cloudflare_sends_max_tokens_and_retries_truncated_json():
    captured = []
    provider = CloudflareProvider(
        api_key="cf-secret-token-1234",
        account_id="cf-account-987654",
        max_tokens=2048,
        max_json_retries=1,
    )
    responses = [
        (200, {"success": True, "result": {"response": '{"summary": "cut off'}}),
        (200, {"success": True, "result": {"response": '{"summary": "complete", "ok": true}'}}),
    ]
    with patch("backend.app.providers.cloudflare_provider.httpx.AsyncClient", _sequence_client(responses, captured)):
        data = await provider._chat_json("sys", "user")

    assert data == {"summary": "complete", "ok": True}
    assert len(captured) == 2
    assert captured[0]["max_tokens"] == 2048
    assert captured[0]["temperature"] == 0.1


@pytest.mark.asyncio
async def test_cloudflare_empty_and_malformed_json_raise_with_redacted_details():
    provider = CloudflareProvider(
        api_key="cf-secret-token-1234",
        account_id="cf-account-987654",
        max_json_retries=1,
    )
    responses = [
        (200, {"success": True, "result": {"response": ""}}),
        (200, {"success": True, "result": {"response": '{"bad": '}}),
    ]
    with patch("backend.app.providers.cloudflare_provider.httpx.AsyncClient", _sequence_client(responses)):
        with pytest.raises(RuntimeError) as exc_info:
            await provider._chat_json("sys", "user")
    msg = str(exc_info.value)
    assert "Cloudflare returned invalid JSON or response data:" in msg
    assert "Expecting value" in msg
    assert "cf-secret-token-1234" not in msg
    assert "cf-account-987654" not in msg


@pytest.mark.asyncio
async def test_cloudflare_unexpected_structure_and_credential_redaction():
    provider = CloudflareProvider(
        api_key="cf-secret-token-1234",
        account_id="cf-account-987654",
        max_json_retries=0,
    )
    # success: false with leaked secrets
    fail_resp = [
        (
            200,
            {
                "success": False,
                "errors": [
                    "Auth failed for cf-secret-token-1234 on cf-account-987654 Authorization: Bearer leakedtok"
                ],
                "result": None,
            },
        )
    ]
    with patch("backend.app.providers.cloudflare_provider.httpx.AsyncClient", _sequence_client(fail_resp)):
        with pytest.raises(RuntimeError) as exc_info:
            await provider._chat_json("sys", "user")
    msg = str(exc_info.value)
    assert "cf-secret-token-1234" not in msg
    assert "cf-account-987654" not in msg
    assert "leakedtok" not in msg
    assert "[REDACTED]" in msg

    # non-object HTTP body
    with patch("backend.app.providers.cloudflare_provider.httpx.AsyncClient", _sequence_client([(200, ["not-a-dict"])])):
        with pytest.raises(RuntimeError):
            await provider._chat_json("sys", "user")


def test_online_mode_blocks_ollama_fallback_in_communication_manager():
    team = AITeamConfig(
        operating_mode="online",
        roles={
            "architect": RoleAssignment(role="architect", provider_id="ollama", model_id="qwen3:4b", verified=True),
            "developer": RoleAssignment(role="developer", provider_id="gemini", model_id="gemini-3-flash-preview", verified=True),
            "reviewer": RoleAssignment(role="reviewer", provider_id="openrouter", model_id="openai/gpt-4o-mini", verified=True),
        },
    )
    val = ROGERSAICommunicationManager.validate_team_config(team)
    assert not val.valid
    assert any("ONLINE mode requires cloud providers only" in e for e in val.errors)
