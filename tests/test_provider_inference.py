import json

import httpx
import pytest

from backend.app.providers import openai_compatible
from backend.app.providers.groq_provider import GroqProvider
from backend.app.providers.openai_provider import OpenAIProvider
from backend.app.models import Blueprint
from backend.app.implementation.models import (
    ImplementationProposal,
    FailureAnalysis,
)


REAL_ASYNC_CLIENT = httpx.AsyncClient

PROVIDERS = [
    pytest.param(GroqProvider, id="groq"),
    pytest.param(OpenAIProvider, id="openai"),
]

BLUEPRINT_DATA = {
    "summary": "A task management application.",
    "requirements": ["Create and manage tasks."],
    "tech_stack": {
        "frontend": "React",
        "backend": "FastAPI",
        "database": "SQLite",
        "ai": "None",
    },
    "architecture": {
        "description": "A simple client-server architecture.",
        "components": ["Frontend", "Backend", "Database"],
    },
    "development_tasks": [
        {
            "title": "Create task API",
            "description": "Implement CRUD endpoints.",
            "priority": "high",
        }
    ],
    "next_steps": ["Implement the backend."],
}

IMPLEMENTATION_DATA = {
    "summary": "Created a task API.",
    "changes": [
        {
            "path": "backend/app/tasks.py",
            "operation": "create",
            "content": "def get_tasks():\n    return []",
        }
    ],
    "tests": ["Verify task retrieval."],
}

FAILURE_DATA = {
    "root_cause": "Missing database initialization.",
    "affected_files": ["backend/app/database.py"],
    "explanation": "The database connection was never initialized.",
    "proposed_fix": "Initialize the database connection.",
    "confidence": 0.95,
}


def make_provider(provider_class):
    return provider_class(api_key="test-api-key")


def install_mock_transport(monkeypatch, content, status_code=200):
    captured = []

    def handler(request):
        captured.append(request)
        return httpx.Response(
            status_code,
            json={
                "choices": [
                    {
                        "message": {
                            "content": content,
                        }
                    }
                ]
            },
        )

    def client_factory(*args, **kwargs):
        return REAL_ASYNC_CLIENT(
            *args,
            transport=httpx.MockTransport(handler),
            **kwargs,
        )

    monkeypatch.setattr(
        openai_compatible.httpx,
        "AsyncClient",
        client_factory,
    )

    return captured


@pytest.mark.asyncio
@pytest.mark.parametrize("provider_class", PROVIDERS)
@pytest.mark.parametrize(
    "operation",
    [
        "generate_blueprint",
        "generate_task_implementation",
        "analyze_failure",
        "generate_repair",
    ],
)
async def test_provider_inference_operations(
    monkeypatch,
    provider_class,
    operation,
):
    provider = make_provider(provider_class)

    if operation == "generate_blueprint":
        payload = BLUEPRINT_DATA
    elif operation == "analyze_failure":
        payload = FAILURE_DATA
    else:
        payload = IMPLEMENTATION_DATA

    requests = install_mock_transport(
        monkeypatch,
        json.dumps(payload),
    )

    if operation == "generate_blueprint":
        result = await provider.generate_blueprint(
            "Task Manager",
            "A task management application.",
        )
        assert isinstance(result, Blueprint)

    elif operation == "generate_task_implementation":
        result = await provider.generate_task_implementation(
            "Create task API",
            "Implement task CRUD endpoints.",
            {"backend": "FastAPI"},
            {"backend/app/main.py": "from fastapi import FastAPI"},
        )
        assert isinstance(result, ImplementationProposal)
        assert result.changes

    elif operation == "analyze_failure":
        result = await provider.analyze_failure(
            "Create task API",
            "Implement task CRUD endpoints.",
            "Database initialization failed.",
            {"backend/app/database.py": "engine = None"},
        )
        assert isinstance(result, FailureAnalysis)

    else:
        analysis = FailureAnalysis.model_validate(FAILURE_DATA)
        result = await provider.generate_repair(
            "Create task API",
            "Implement task CRUD endpoints.",
            analysis,
            "Database initialization failed.",
            {"backend/app/database.py": "engine = None"},
            1,
        )
        assert isinstance(result, ImplementationProposal)
        assert result.changes

    assert len(requests) == 1
    assert requests[0].headers["authorization"] == "Bearer test-api-key"

    request_data = json.loads(requests[0].content)
    assert request_data["model"] == provider.model
    assert request_data["response_format"] == {"type": "json_object"}


@pytest.mark.asyncio
@pytest.mark.parametrize("provider_class", PROVIDERS)
async def test_provider_rejects_invalid_json(
    monkeypatch,
    provider_class,
):
    provider = make_provider(provider_class)
    install_mock_transport(monkeypatch, "{invalid json")

    with pytest.raises(RuntimeError, match="invalid JSON"):
        await provider.generate_blueprint("Test", "Test project")


@pytest.mark.asyncio
@pytest.mark.parametrize("provider_class", PROVIDERS)
async def test_provider_rejects_empty_implementation(
    monkeypatch,
    provider_class,
):
    provider = make_provider(provider_class)

    payload = {
        "summary": "No changes generated.",
        "changes": [],
        "tests": [],
    }

    install_mock_transport(monkeypatch, json.dumps(payload))

    with pytest.raises(RuntimeError, match="no file changes"):
        await provider.generate_task_implementation(
            "Create API",
            "Create an API.",
            {},
            {},
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("provider_class", PROVIDERS)
async def test_provider_rejects_empty_repair(
    monkeypatch,
    provider_class,
):
    provider = make_provider(provider_class)

    payload = {
        "summary": "No repair generated.",
        "changes": [],
        "tests": [],
    }

    install_mock_transport(monkeypatch, json.dumps(payload))

    analysis = FailureAnalysis.model_validate(FAILURE_DATA)

    with pytest.raises(RuntimeError, match="no file changes"):
        await provider.generate_repair(
            "Create API",
            "Create an API.",
            analysis,
            "Test failed.",
            {},
            1,
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("provider_class", PROVIDERS)
async def test_provider_handles_http_errors(
    monkeypatch,
    provider_class,
):
    provider = make_provider(provider_class)
    install_mock_transport(
        monkeypatch,
        json.dumps(BLUEPRINT_DATA),
        status_code=429,
    )

    with pytest.raises(RuntimeError, match="API error"):
        await provider.generate_blueprint("Test", "Test project")


@pytest.mark.asyncio
@pytest.mark.parametrize("provider_class", PROVIDERS)
async def test_provider_requires_api_key(
    provider_class,
):
    provider = provider_class(api_key="")

    with pytest.raises(ValueError, match="API key is not configured"):
        await provider.generate_blueprint("Test", "Test project")


@pytest.mark.asyncio
@pytest.mark.parametrize("provider_class", PROVIDERS)
async def test_provider_rejects_invalid_blueprint(
    monkeypatch,
    provider_class,
):
    provider = make_provider(provider_class)

    install_mock_transport(
        monkeypatch,
        json.dumps({"summary": "Incomplete blueprint"}),
    )

    with pytest.raises(RuntimeError, match="invalid Blueprint"):
        await provider.generate_blueprint("Test", "Test project")
