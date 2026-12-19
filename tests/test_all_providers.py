import json
from types import SimpleNamespace
import pytest
import httpx

from backend.app.providers.gemini_provider import GeminiProvider
from backend.app.providers.anthropic_provider import AnthropicProvider
from backend.app.providers.openrouter_provider import OpenRouterProvider
from backend.app.providers.cloudflare_provider import CloudflareProvider
from backend.app.providers.huggingface_provider import HuggingFaceProvider
from backend.app.providers.ollama_provider import OllamaProvider
from backend.app.providers import resolver


class _MockResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload
        self.text = json.dumps(payload)
        self.headers = {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                "error",
                request=httpx.Request("POST", "https://example.com"),
                response=httpx.Response(self.status_code, text=self.text),
            )


def _patch_httpx(monkeypatch, response_factory):
    class _MockClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, **kwargs):
            return response_factory("POST", url, kwargs)

        async def get(self, url, **kwargs):
            return response_factory("GET", url, kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", _MockClient)


@pytest.mark.asyncio
async def test_gemini_provider_blueprint_and_review(monkeypatch):
    def responder(method, url, kwargs):
        assert "x-goog-api-key" in kwargs["headers"]
        body = kwargs["json"]
        if "Review" in body["systemInstruction"]["parts"][0]["text"] or "code reviewer" in body["systemInstruction"]["parts"][0]["text"]:
            payload = {
                "candidates": [{"content": {"parts": [{"text": json.dumps({
                    "approved": True,
                    "summary": "Looks good",
                    "architecture_compliant": True,
                    "security_compliant": True,
                    "findings": []
                })}]}}],
                "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5, "totalTokenCount": 15}
            }
        else:
            payload = {
                "candidates": [{"content": {"parts": [{"text": json.dumps({
                    "summary": "Gemini BP",
                    "requirements": ["Req 1"],
                    "tech_stack": {"frontend": "React", "backend": "FastAPI", "database": "SQLite", "ai": "Gemini"},
                    "architecture": {"description": "Layered", "components": ["API"]},
                    "development_tasks": [{"title": "Init", "description": "Setup", "priority": "high"}],
                    "next_steps": ["Run tests"]
                })}]}}],
                "usageMetadata": {"promptTokenCount": 20, "candidatesTokenCount": 30, "totalTokenCount": 50}
            }
        return _MockResponse(200, payload)

    _patch_httpx(monkeypatch, responder)
    prov = GeminiProvider(api_key="test-gem-key", model="gemini-2.5-flash")
    bp = await prov.generate_blueprint("Demo", "Build API")
    assert bp.summary == "Gemini BP"
    assert prov.last_usage["total_tokens"] == 50

    rev = await prov.review_implementation("Init", "Setup", {}, [{"path": "a.py", "operation": "create", "content": "x=1"}], {})
    assert rev.approved is True
    assert rev.reviewer_provider == "gemini"


@pytest.mark.asyncio
async def test_anthropic_provider_capability_and_blueprint(monkeypatch):
    def responder(method, url, kwargs):
        assert kwargs["headers"]["x-api-key"] == "test-ant-key"
        assert kwargs["headers"]["anthropic-version"] == "2023-06-01"
        payload = {
            "content": [{"type": "text", "text": json.dumps({"ok": True})}],
            "usage": {"input_tokens": 5, "output_tokens": 3}
        }
        return _MockResponse(200, payload)

    _patch_httpx(monkeypatch, responder)
    prov = AnthropicProvider(api_key="test-ant-key", model="claude-3-5-haiku-latest")
    cap = await prov.check_capability()
    assert cap["ok"] is True
    assert cap["provider_id"] == "anthropic"
    assert prov.last_usage["total_tokens"] == 8


@pytest.mark.asyncio
async def test_cloudflare_and_openrouter_and_huggingface(monkeypatch):
    def responder(method, url, kwargs):
        if "cloudflare.com" in url:
            return _MockResponse(200, {"result": {"response": json.dumps({"ok": True})}})
        return _MockResponse(200, {
            "choices": [{"message": {"content": json.dumps({"ok": True})}}],
            "usage": {"prompt_tokens": 4, "completion_tokens": 2, "total_tokens": 6}
        })

    _patch_httpx(monkeypatch, responder)

    cf = CloudflareProvider(api_key="cf-tok", account_id="cf-acc", model="@cf/meta/llama-3.1-8b-instruct")
    assert (await cf.check_capability())["ok"] is True

    orr = OpenRouterProvider(api_key="or-key", model="openai/gpt-4o-mini")
    assert (await orr.check_capability())["ok"] is True

    hf = HuggingFaceProvider(api_key="hf-key", model="Qwen/Qwen2.5-Coder-32B-Instruct")
    assert (await hf.check_capability())["ok"] is True


@pytest.mark.asyncio
async def test_ollama_discovery_unload_and_capability(monkeypatch):
    def responder(method, url, kwargs):
        if url.endswith("/api/tags"):
            return _MockResponse(200, {"models": [{"name": "qwen3:4b"}, {"name": "llama3.2:3b"}]})
        if url.endswith("/api/generate"):
            assert kwargs["json"]["keep_alive"] == 0
            return _MockResponse(200, {"done": True})
        return _MockResponse(200, {
            "message": {"content": json.dumps({"ok": True})},
            "prompt_eval_count": 7,
            "eval_count": 3,
        })

    _patch_httpx(monkeypatch, responder)
    oll = OllamaProvider(model="qwen3:4b")
    models = await oll.list_models()
    assert "qwen3:4b" in models
    cap = await oll.check_capability()
    assert cap["ok"] is True
    assert cap["is_local"] is True
    assert await oll.unload_model() is True


def test_resolver_supports_all_cloud_providers(monkeypatch):
    monkeypatch.setattr(
        resolver.VaultService,
        "list_credentials",
        staticmethod(lambda uid: [SimpleNamespace(id="c1", provider="cloudflare")]),
    )
    monkeypatch.setattr(
        resolver.VaultService,
        "decrypt_credential_details",
        staticmethod(lambda uid, cid: ("cloudflare", "cf-secret", "cf-account")),
    )
    prov = resolver.resolve_provider("cloudflare", model="@cf/meta/llama-3.1-8b-instruct", user_id="u1")
    assert isinstance(prov, CloudflareProvider)
    assert prov.account_id == "cf-account"
