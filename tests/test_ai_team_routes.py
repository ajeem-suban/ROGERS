from httpx import ASGITransport, AsyncClient
import pytest

from backend.app.main import app


@pytest.mark.asyncio
async def test_ollama_discovery_endpoint(monkeypatch):
    async def mock_list_models(self):
        return ["qwen3:4b", "qwen2.5-coder:7b", "llama3.2:3b"]

    monkeypatch.setattr("backend.app.providers.ollama_provider.OllamaProvider.list_models", mock_list_models)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.get("/api/ai/ollama/models")
        assert res.status_code == 200
        data = res.json()
        assert data["available"] is True
        assert "qwen3:4b" in data["models"]


@pytest.mark.asyncio
async def test_ai_team_validate_and_verify_endpoints(monkeypatch):
    async def mock_verify(cls, team, user_id=None, allow_env_fallback=True):
        for r in team.roles.values():
            r.verified = True
        validation = cls.validate_team_config(team, require_verified=True)
        return team, validation

    monkeypatch.setattr(
        "backend.app.ai.communication_manager.ROGERSAICommunicationManager.verify_team_capabilities",
        classmethod(mock_verify),
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        # Invalid online team (duplicate model)
        bad_payload = {
            "operating_mode": "online",
            "roles": {
                "architect": {"role": "architect", "provider_id": "openai", "model_id": "gpt-4o-mini"},
                "developer": {"role": "developer", "provider_id": "openai", "model_id": "gpt-4o-mini"},
                "reviewer": {"role": "reviewer", "provider_id": "openai", "model_id": "gpt-4o-mini"},
            },
        }
        res_bad = await ac.post("/api/ai/team/validate", json=bad_payload)
        assert res_bad.status_code == 200
        assert res_bad.json()["valid"] is False

        # Valid online team (3 distinct models)
        good_payload = {
            "operating_mode": "online",
            "roles": {
                "architect": {"role": "architect", "provider_id": "gemini", "model_id": "gemini-2.5-flash"},
                "developer": {"role": "developer", "provider_id": "anthropic", "model_id": "claude-3-5-haiku-latest"},
                "reviewer": {"role": "reviewer", "provider_id": "groq", "model_id": "llama-3.3-70b-versatile"},
            },
        }
        res_verify = await ac.post("/api/ai/team/verify", json=good_payload)
        assert res_verify.status_code == 200
        body = res_verify.json()
        assert body["validation"]["valid"] is True
        assert body["validation"]["distinct_models_count"] == 3


@pytest.mark.asyncio
async def test_project_ai_team_and_communications_endpoints():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        create_res = await ac.post(
            "/api/projects",
            json={"name": "TeamTest", "idea": "Test multi-AI project"},
        )
        assert create_res.status_code == 201
        project_id = create_res.json()["id"]

        team_payload = {
            "operating_mode": "local",
            "roles": {
                "architect": {"role": "architect", "provider_id": "ollama", "model_id": "qwen3:4b", "is_local": True},
                "developer": {"role": "developer", "provider_id": "ollama", "model_id": "qwen2.5-coder:7b", "is_local": True},
                "reviewer": {"role": "reviewer", "provider_id": "ollama", "model_id": "llama3.2:3b", "is_local": True},
            },
        }
        put_res = await ac.put(f"/api/projects/{project_id}/ai/team", json=team_payload)
        assert put_res.status_code == 200
        assert put_res.json()["validation"]["valid"] is True

        comm_res = await ac.get(f"/api/projects/{project_id}/ai/communications")
        assert comm_res.status_code == 200
        assert comm_res.json()["ai_team_config"]["operating_mode"] == "local"
