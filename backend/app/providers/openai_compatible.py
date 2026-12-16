import json
from typing import Any, Dict, Optional

import httpx
from pydantic import ValidationError

from .base import AIProvider
from .ollama_provider import (
    BLUEPRINT_SYSTEM_PROMPT,
    IMPLEMENTATION_SYSTEM_PROMPT,
    FAILURE_SYSTEM_PROMPT,
    REPAIR_SYSTEM_PROMPT,
)
from ..models import Blueprint
from ..implementation.models import ImplementationProposal, FailureAnalysis


class OpenAICompatibleProvider(AIProvider):
    """Shared implementation for OpenAI-compatible chat completion APIs."""

    def __init__(
        self,
        api_key: str,
        model: str,
        endpoint: str,
        provider_name: str,
        timeout: float = 90.0,
    ):
        self.api_key = api_key
        self.model = model
        self.endpoint = endpoint.rstrip("/")
        self.provider_name = provider_name
        self.timeout = timeout

    @property
    def name(self) -> str:
        return f"{self.provider_name} ({self.model})"

    async def _chat_json(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        if not self.api_key:
            raise ValueError(f"{self.provider_name} API key is not configured.")

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    self.endpoint,
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "temperature": 0.1,
                        "response_format": {"type": "json_object"},
                    },
                )

                if response.status_code != 200:
                    raise RuntimeError(
                        f"{self.provider_name} API error "
                        f"({response.status_code}): {response.text[:1000]}"
                    )

                result = response.json()
                content = result["choices"][0]["message"]["content"]

                if not isinstance(content, str) or not content.strip():
                    raise ValueError("Provider returned empty message content.")

                parsed = json.loads(content)

                if not isinstance(parsed, dict):
                    raise ValueError("Expected a JSON object from the provider.")

                return parsed

        except (httpx.TimeoutException, httpx.RequestError) as exc:
            raise RuntimeError(
                f"{self.provider_name} request failed: {exc}"
            ) from exc
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(
                f"{self.provider_name} returned invalid JSON or response data: {exc}"
            ) from exc

    async def generate_blueprint(
        self, project_name: str, project_idea: str
    ) -> Blueprint:
        prompt = (
            f"Project name:\n{project_name}\n\n"
            f"Project idea:\n{project_idea}"
        )
        data = await self._chat_json(BLUEPRINT_SYSTEM_PROMPT, prompt)

        try:
            return Blueprint.model_validate(data)
        except ValidationError as exc:
            raise RuntimeError(
                f"{self.provider_name} generated an invalid Blueprint: {exc}"
            ) from exc

    async def generate_task_implementation(
        self,
        task_title: str,
        task_description: str,
        project_context: Dict[str, Any],
        relevant_files: Dict[str, str],
    ) -> ImplementationProposal:
        prompt = json.dumps(
            {
                "task_title": task_title,
                "task_description": task_description,
                "project_context": project_context,
                "relevant_files": relevant_files,
            },
            ensure_ascii=False,
            indent=2,
        )

        data = await self._chat_json(IMPLEMENTATION_SYSTEM_PROMPT, prompt)

        try:
            proposal = ImplementationProposal.model_validate(data)
        except ValidationError as exc:
            raise RuntimeError(
                f"{self.provider_name} generated an invalid implementation proposal: {exc}"
            ) from exc

        if not proposal.changes:
            raise RuntimeError(
                f"{self.provider_name} returned an implementation proposal with no file changes."
            )

        return proposal

    async def analyze_failure(
        self,
        task_title: str,
        task_description: str,
        test_output: str,
        relevant_files: Dict[str, str],
        current_implementation: Optional[ImplementationProposal] = None,
    ) -> FailureAnalysis:
        prompt = json.dumps(
            {
                "task_title": task_title,
                "task_description": task_description,
                "test_output": test_output,
                "relevant_files": relevant_files,
                "current_implementation": (
                    current_implementation.model_dump()
                    if current_implementation else None
                ),
            },
            ensure_ascii=False,
            indent=2,
        )

        data = await self._chat_json(FAILURE_SYSTEM_PROMPT, prompt)

        try:
            return FailureAnalysis.model_validate(data)
        except ValidationError as exc:
            raise RuntimeError(
                f"{self.provider_name} generated an invalid failure analysis: {exc}"
            ) from exc

    async def generate_repair(
        self,
        task_title: str,
        task_description: str,
        failure_analysis: FailureAnalysis,
        test_output: str,
        relevant_files: Dict[str, str],
        attempt: int,
    ) -> ImplementationProposal:
        prompt = json.dumps(
            {
                "task_title": task_title,
                "task_description": task_description,
                "failure_analysis": failure_analysis.model_dump(),
                "test_output": test_output,
                "relevant_files": relevant_files,
                "repair_attempt": attempt,
                "maximum_repair_attempts": 3,
            },
            ensure_ascii=False,
            indent=2,
        )

        data = await self._chat_json(REPAIR_SYSTEM_PROMPT, prompt)

        try:
            proposal = ImplementationProposal.model_validate(data)
        except ValidationError as exc:
            raise RuntimeError(
                f"{self.provider_name} generated an invalid repair proposal: {exc}"
            ) from exc

        if not proposal.changes:
            raise RuntimeError(
                f"{self.provider_name} returned a repair proposal with no file changes."
            )

        return proposal
