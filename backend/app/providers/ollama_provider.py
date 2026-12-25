
import asyncio
import json
import os
import re
from typing import Any, Dict, List, Optional

import httpx
from pydantic import ValidationError

from .base import AIProvider
from ..models import Blueprint
from ..implementation.models import (
    ImplementationProposal,
    FailureAnalysis,
    ReviewResult,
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


REVIEW_SYSTEM_PROMPT = """You are ROGERS, an independent senior code reviewer and security auditor.

Review the proposed implementation against the project architecture, task requirements,
error handling, security best practices, and API contracts.

Return ONLY valid JSON:
{
  "approved": true,
  "summary": "Concise review assessment",
  "architecture_compliant": true,
  "security_compliant": true,
  "findings": [
    {
      "severity": "critical|high|medium|low|info",
      "file": "relative/path",
      "explanation": "Specific technical issue",
      "recommendation": "Actionable fix"
    }
  ]
}

Rules:
- Do not automatically approve work; verify correctness, security, and completeness.
- Flag any critical or high severity security, logic, or contract issues and set approved to false.
- Treat generated code as untrusted input; check for path traversal, injection, hardcoded secrets, and missing error handling.
- Reference only files and symbols actually present in the supplied changes or relevant_files.
"""


def extract_json_object(raw_content: str) -> Dict[str, Any]:
    """Parses a JSON object, stripping markdown fences or surrounding prose if present.

    Raises ValueError / json.JSONDecodeError if no valid JSON object can be parsed.
    Never fabricates data or accepts non-object JSON.
    """
    text = raw_content.strip()
    if not text:
        raise ValueError("Empty model response")

    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()

    # 1. Fast path: clean JSON object
    try:
        parsed = json.loads(text)
        if not isinstance(parsed, dict):
            raise ValueError("Expected a JSON object from the model")
        return parsed
    except json.JSONDecodeError as first_err:
        # 2. Extract first fenced JSON block if model wrapped it in prose
        fence_match = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", text, flags=re.IGNORECASE)
        candidates: List[str] = []
        if fence_match:
            candidates.append(fence_match.group(1).strip())

        # 3. Extract outermost balanced { ... } block
        first_brace = text.find("{")
        last_brace = text.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            candidates.append(text[first_brace : last_brace + 1].strip())

        for cand in candidates:
            try:
                parsed = json.loads(cand)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                # 4. Retry candidate with trailing commas before } or ] removed
                cleaned = re.sub(r",\s*([}\]])", r"\1", cand)
                try:
                    parsed = json.loads(cleaned)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    continue

        # Re-raise the original JSONDecodeError with line/column diagnostics preserved
        raise first_err


class OllamaProvider(AIProvider):
    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: float = 180.0,
        num_ctx: Optional[int] = None,
        keep_alive: Optional[Any] = None,
        max_retries: int = 1,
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
        self.num_ctx = num_ctx or int(os.getenv("OLLAMA_NUM_CTX", "4096"))
        self.keep_alive = keep_alive
        self.max_retries = max(0, max_retries)
        self.last_usage: Optional[Dict[str, int]] = None

    @property
    def name(self) -> str:
        return f"ollama ({self.model})"

    @property
    def provider_id(self) -> str:
        return "ollama"

    @property
    def model_id(self) -> str:
        return self.model

    @property
    def is_local(self) -> bool:
        return True

    async def _chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> Dict[str, Any]:

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "format": "json",
            "options": {
                "temperature": 0.1,
                "num_ctx": self.num_ctx,
            },
        }
        if self.keep_alive is not None:
            payload["keep_alive"] = self.keep_alive

        last_exc: Optional[Exception] = None
        response: Optional[httpx.Response] = None

        for attempt in range(self.max_retries + 1):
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
                    if response.status_code >= 500 and attempt < self.max_retries:
                        await asyncio.sleep(0.5 * (attempt + 1))
                        continue
                    response.raise_for_status()
                    break

            except httpx.ConnectError as exc:
                raise RuntimeError(
                    "Cannot connect to Ollama. "
                    "Check that 'ollama serve' is running."
                ) from exc

            except httpx.TimeoutException as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    await asyncio.sleep(0.5 * (attempt + 1))
                    continue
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
                last_exc = exc
                if attempt < self.max_retries:
                    await asyncio.sleep(0.5 * (attempt + 1))
                    continue
                raise RuntimeError(
                    f"Ollama request failed: {exc}"
                ) from exc

        if response is None:
            raise RuntimeError(f"Ollama request failed: {last_exc}")

        try:
            result = response.json()
            prompt_tokens = int(result.get("prompt_eval_count") or 0)
            completion_tokens = int(result.get("eval_count") or 0)
            self.last_usage = {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            }
            content = result["message"]["content"]

            if not isinstance(content, str) or not content.strip():
                raise ValueError("Empty model response")

            return extract_json_object(content)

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

    async def review_implementation(
        self,
        task_title: str,
        task_description: str,
        project_context: Dict[str, Any],
        proposed_changes: List[Dict[str, Any]],
        relevant_files: Dict[str, str],
    ) -> ReviewResult:
        prompt = json.dumps(
            {
                "task_title": task_title,
                "task_description": task_description,
                "project_context": project_context,
                "proposed_changes": proposed_changes,
                "relevant_files": relevant_files,
            },
            ensure_ascii=False,
            indent=2,
        )
        data = await self._chat_json(REVIEW_SYSTEM_PROMPT, prompt)
        try:
            review = ReviewResult.model_validate(data)
            review.reviewer_provider = self.provider_id
            review.reviewer_model = self.model_id
            return review
        except ValidationError as exc:
            raise RuntimeError(
                f"Ollama generated an invalid review result: {exc}"
            ) from exc

    async def list_models(self) -> List[str]:
        """Discovers locally installed models from Ollama /api/tags."""
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(10.0, connect=5.0)
            ) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                response.raise_for_status()
                data = response.json()
                models = data.get("models", [])
                return [
                    m["name"]
                    for m in models
                    if isinstance(m, dict) and isinstance(m.get("name"), str)
                ]
        except Exception as exc:
            raise RuntimeError(
                f"Failed to list Ollama models from {self.base_url}: {exc}"
            ) from exc

    async def unload_model(self) -> bool:
        """Unloads the current model from Ollama memory to free resources."""
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(10.0, connect=5.0)
            ) as client:
                response = await client.post(
                    f"{self.base_url}/api/generate",
                    json={"model": self.model, "prompt": "", "keep_alive": 0},
                )
                return response.status_code == 200
        except Exception:
            return False

    async def check_capability(self) -> Dict[str, Any]:
        """Verifies Ollama connection, model availability, and JSON generation."""
        try:
            installed = await self.list_models()
        except Exception as exc:
            return {
                "provider_id": self.provider_id,
                "model_id": self.model,
                "is_local": True,
                "ok": False,
                "error": str(exc),
            }

        if installed and self.model not in installed and f"{self.model}:latest" not in installed:
            return {
                "provider_id": self.provider_id,
                "model_id": self.model,
                "is_local": True,
                "ok": False,
                "installed_models": installed,
                "error": f"Model '{self.model}' is not installed in Ollama. Installed: {', '.join(installed[:10])}",
            }

        try:
            data = await self._chat_json(
                "Return ONLY valid JSON: {\"ok\": true}",
                "Verify capability.",
            )
            ok = bool(data.get("ok", True)) if isinstance(data, dict) else False
            return {
                "provider_id": self.provider_id,
                "model_id": self.model,
                "is_local": True,
                "ok": ok,
                "installed_models": installed,
                "usage": self.last_usage,
            }
        except Exception as exc:
            return {
                "provider_id": self.provider_id,
                "model_id": self.model,
                "is_local": True,
                "ok": False,
                "installed_models": installed,
                "error": str(exc),
            }
