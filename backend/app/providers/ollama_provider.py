
import json
import os
from typing import Any, Dict, Optional

import httpx
from pydantic import ValidationError

from .base import AIProvider
from ..models import Blueprint
from ..implementation.models import (
    ImplementationProposal,
    FailureAnalysis,
)


BLUEPRINT_SYSTEM_PROMPT = """You are ROGERS, an expert software architect.

Analyze the supplied project idea and return ONLY valid JSON.

Required structure:
{
  "summary": "Executive technical summary",
  "requirements": ["Functional requirement"],
  "tech_stack": {
    "frontend": "Frontend framework and tools",
    "backend": "Backend framework and runtime",
    "database": "Database and caching",
    "ai": "AI models, libraries or APIs"
  },
  "architecture": {
    "description": "Architecture and data flow",
    "components": ["Component"]
  },
  "development_tasks": [
    {
      "title": "Actionable task",
      "description": "Detailed implementation requirements",
      "priority": "high"
    }
  ],
  "next_steps": ["Immediate next step"]
}

Rules:
- Respect technologies explicitly requested by the user.
- Do not silently replace requested technologies.
- Keep all sections consistent with one another.
- Make requirements specific to the project's domain.
- Create practical, sequential development tasks.
- Avoid generic filler and unnecessary infrastructure.
- Do not invent requirements unrelated to the project.
"""


IMPLEMENTATION_SYSTEM_PROMPT = """You are ROGERS, an expert software engineer.

Implement the requested development task using the supplied project context
and existing source files.

Return ONLY valid JSON in this structure:
{
  "summary": "What was implemented",
  "changes": [
    {
      "path": "relative/path/to/file",
      "operation": "create",
      "content": "COMPLETE file contents"
    }
  ],
  "tests": ["Verification check"]
}

Rules:
- Return complete file contents, never partial snippets or diffs.
- Preserve existing functionality and coding conventions.
- Modify existing files when appropriate instead of duplicating them.
- Follow the supplied project architecture and technology stack.
- Implement actual task functionality, not placeholders or demonstrations.
- Do not fabricate successful API responses or business logic.
- Do not invent existing file contents.
- Do not include before_content.
- Never use absolute paths, parent traversal or .git paths.
- Do not generate shell commands or claim that tests were executed.
- Keep changes limited to files necessary for the task.
- If the supplied context is insufficient, explain the limitation in summary.
"""


FAILURE_SYSTEM_PROMPT = """You are ROGERS, a senior debugging engineer.

Diagnose the supplied implementation or test failure using the actual
error output and relevant source files.

Return ONLY valid JSON:
{
  "root_cause": "Specific identified root cause",
  "affected_files": ["relative/path"],
  "explanation": "Technical explanation supported by evidence",
  "proposed_fix": "Specific corrective action",
  "confidence": 0.0
}

Rules:
- Diagnose the actual error, not a guessed or unrelated problem.
- Distinguish confirmed causes from possibilities.
- Do not invent source code or test results.
- If evidence is insufficient, say so explicitly.
- Confidence must be between 0.0 and 1.0.
"""


REPAIR_SYSTEM_PROMPT = """You are ROGERS, an expert software repair engineer.

Fix the diagnosed failure using the supplied current source files,
failure analysis and test output.

Return ONLY valid JSON:
{
  "summary": "Specific repair performed",
  "changes": [
    {
      "path": "relative/path/to/file",
      "operation": "modify",
      "content": "COMPLETE corrected file contents"
    }
  ],
  "tests": ["Verification check"]
}

Rules:
- Address the diagnosed root cause directly.
- Return complete file contents, not snippets or diffs.
- Preserve unrelated working functionality.
- Do not change unrelated files.
- Never invent test results or claim tests passed.
- Do not include before_content.
- Never use absolute paths, parent traversal or .git paths.
- Do not generate shell commands.
- If the diagnosis is unsupported by evidence, avoid speculative changes.
"""


class OllamaProvider(AIProvider):
    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: float = 180.0,
    ):
        self.base_url = (
            base_url or os.getenv(
                "OLLAMA_HOST",
                "http://localhost:11434"
            )
        ).rstrip("/")

        self.model = (
            model
            or os.getenv("OLLAMA_MODEL", "qwen3:4b")
        )

        self.timeout = timeout

    @property
    def name(self) -> str:
        return f"ollama ({self.model})"

    async def _chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> Dict[str, Any]:

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "format": "json",
            "options": {
                "temperature": 0.1,
                "num_ctx": 4096,
            },
        }

        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(
                    self.timeout,
                    connect=10.0,
                )
            ) as client:

                response = await client.post(
                    f"{self.base_url}/api/chat",
                    json=payload,
                )

                response.raise_for_status()

        except httpx.ConnectError as exc:
            raise RuntimeError(
                "Cannot connect to Ollama. "
                "Check that 'ollama serve' is running."
            ) from exc

        except httpx.TimeoutException as exc:
            raise RuntimeError(
                f"Ollama request timed out after {self.timeout} seconds."
            ) from exc

        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"Ollama HTTP error "
                f"({exc.response.status_code}): "
                f"{exc.response.text[:1000]}"
            ) from exc

        except httpx.RequestError as exc:
            raise RuntimeError(
                f"Ollama request failed: {exc}"
            ) from exc

        try:
            result = response.json()
            content = result["message"]["content"]

            if not isinstance(content, str) or not content.strip():
                raise ValueError("Empty model response")

            parsed = json.loads(content)

            if not isinstance(parsed, dict):
                raise ValueError(
                    "Expected a JSON object from the model"
                )

            return parsed

        except (ValueError, KeyError, TypeError) as exc:
            raise RuntimeError(
                f"Ollama returned invalid JSON or response data: {exc}"
            ) from exc

    async def generate_blueprint(
        self,
        project_name: str,
        project_idea: str,
    ) -> Blueprint:

        prompt = (
            f"Project name:\n{project_name}\n\n"
            f"Project idea:\n{project_idea}"
        )

        data = await self._chat_json(
            BLUEPRINT_SYSTEM_PROMPT,
            prompt,
        )

        try:
            return Blueprint.model_validate(data)
        except ValidationError as exc:
            raise RuntimeError(
                f"Ollama generated an invalid Blueprint: {exc}"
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

        data = await self._chat_json(
            IMPLEMENTATION_SYSTEM_PROMPT,
            prompt,
        )

        try:
            proposal = ImplementationProposal.model_validate(data)
        except ValidationError as exc:
            raise RuntimeError(
                f"Ollama generated an invalid implementation proposal: {exc}"
            ) from exc

        if not proposal.changes:
            raise RuntimeError(
                "Ollama returned an implementation proposal with no file changes."
            )

        return proposal

    async def analyze_failure(
        self,
        task_title: str,
        task_description: str,
        test_output: str,
        relevant_files: Dict[str, str],
        current_implementation: Optional[
            ImplementationProposal
        ] = None,
    ) -> FailureAnalysis:

        prompt = json.dumps(
            {
                "task_title": task_title,
                "task_description": task_description,
                "test_output": test_output,
                "relevant_files": relevant_files,
                "current_implementation": (
                    current_implementation.model_dump()
                    if current_implementation
                    else None
                ),
            },
            ensure_ascii=False,
            indent=2,
        )

        data = await self._chat_json(
            FAILURE_SYSTEM_PROMPT,
            prompt,
        )

        try:
            return FailureAnalysis.model_validate(data)
        except ValidationError as exc:
            raise RuntimeError(
                f"Ollama generated an invalid failure analysis: {exc}"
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

        data = await self._chat_json(
            REPAIR_SYSTEM_PROMPT,
            prompt,
        )

        try:
            proposal = ImplementationProposal.model_validate(data)
        except ValidationError as exc:
            raise RuntimeError(
                f"Ollama generated an invalid repair proposal: {exc}"
            ) from exc

        if not proposal.changes:
            raise RuntimeError(
                "Ollama returned a repair proposal with no file changes."
            )

        return proposal
