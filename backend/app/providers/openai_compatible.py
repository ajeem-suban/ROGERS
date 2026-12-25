import asyncio
import json
from typing import Any, Dict, List, Optional

import httpx
from pydantic import ValidationError

from .base import AIProvider
from .ollama_provider import (
    BLUEPRINT_SYSTEM_PROMPT,
    IMPLEMENTATION_SYSTEM_PROMPT,
    FAILURE_SYSTEM_PROMPT,
    REPAIR_SYSTEM_PROMPT,
    REVIEW_SYSTEM_PROMPT,
    extract_json_object,
)
from ..ai.rate_limits import ProviderRateLimitManager, classify_provider_error
from ..ai.token_budget import ContextBudgetManager
from ..models import Blueprint
from ..implementation.models import ImplementationProposal, FailureAnalysis, ReviewResult


class OpenAICompatibleProvider(AIProvider):
    """Shared implementation for OpenAI-compatible chat completion APIs."""

    def __init__(
        self,
        api_key: str,
        model: str,
        endpoint: str,
        provider_name: str,
        timeout: float = 90.0,
        extra_headers: Optional[Dict[str, str]] = None,
        supports_response_format: bool = True,
        max_retries: int = 2,
        canonical_provider_id: Optional[str] = None,
    ):
        self.api_key = api_key
        self.model = model
        self.endpoint = endpoint.rstrip("/")
        self.provider_name = provider_name
        self.timeout = timeout
        self.extra_headers = extra_headers or {}
        self.supports_response_format = supports_response_format
        self.max_retries = max(0, max_retries)
        self._canonical_provider_id = canonical_provider_id
        self.last_usage: Optional[Dict[str, int]] = None

    @property
    def name(self) -> str:
        return f"{self.provider_name} ({self.model})"

    @property
    def provider_id(self) -> str:
        if self._canonical_provider_id:
            return self._canonical_provider_id
        return self.provider_name.strip().lower().replace(" ", "")

    @property
    def model_id(self) -> str:
        return self.model

    async def _chat_json(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        if not self.api_key:
            raise ValueError(f"{self.provider_name} API key is not configured.")

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            **self.extra_headers,
        }
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1,
        }
        if self.supports_response_format:
            payload["response_format"] = {"type": "json_object"}

        response: Optional[httpx.Response] = None
        last_exc: Optional[Exception] = None

        try:
            for attempt in range(self.max_retries + 1):
                try:
                    async with httpx.AsyncClient(timeout=self.timeout) as client:
                        response = await client.post(
                            self.endpoint,
                            headers=headers,
                            json=payload,
                        )
                except (httpx.TimeoutException, httpx.RequestError) as exc:
                    last_exc = exc
                    if attempt < self.max_retries:
                        await asyncio.sleep(0.5 * (attempt + 1))
                        continue
                    raise

                # Fallback if endpoint rejects response_format
                if (
                    response.status_code == 400
                    and "response_format" in payload
                    and "response_format" in response.text.lower()
                ):
                    payload.pop("response_format", None)
                    continue

                resp_headers = dict(getattr(response, "headers", None) or {})
                scope_uid = getattr(self, "_user_id", None)
                ProviderRateLimitManager.update_from_headers(
                    self.provider_id,
                    self.model,
                    resp_headers,
                    user_id=scope_uid,
                    mark_success=(response.status_code == 200),
                )

                if response.status_code in (429, 500, 502, 503, 504):
                    classified = classify_provider_error(
                        provider_id=self.provider_id,
                        status_code=response.status_code,
                        body_text=response.text[:1000],
                        headers=resp_headers,
                        secrets=[self.api_key],
                    )
                    ProviderRateLimitManager.record_error(
                        self.provider_id, self.model, classified, user_id=scope_uid
                    )
                    # Do NOT blindly retry unchanged requests on TPM exhaustion or daily quota
                    if response.status_code == 429 and (
                        not classified.retryable or classified.should_reduce_context
                    ):
                        break
                    if attempt < self.max_retries:
                        delay = (
                            min(classified.retry_after_seconds, 5.0)
                            if classified.retry_after_seconds is not None
                            else 0.75 * (attempt + 1)
                        )
                        await asyncio.sleep(max(0.1, delay))
                        continue

                if response.status_code == 413:
                    classified = classify_provider_error(
                        provider_id=self.provider_id,
                        status_code=413,
                        body_text=response.text[:1000],
                        headers=resp_headers,
                        secrets=[self.api_key],
                    )
                    ProviderRateLimitManager.record_error(
                        self.provider_id, self.model, classified, user_id=scope_uid
                    )
                    break

                break

            if response is None:
                raise RuntimeError(f"{self.provider_name} request failed: {last_exc}")

            if response.status_code != 200:
                classified = classify_provider_error(
                    provider_id=self.provider_id,
                    status_code=response.status_code,
                    body_text=response.text[:1000],
                    headers=dict(getattr(response, "headers", None) or {}),
                    secrets=[self.api_key],
                )
                ProviderRateLimitManager.record_error(
                    self.provider_id, self.model, classified, user_id=getattr(self, "_user_id", None)
                )
                raise RuntimeError(
                    f"{self.provider_name} API error "
                    f"({response.status_code}): {classified.sanitized_message}"
                )

            result = response.json()
            usage = result.get("usage")
            if isinstance(usage, dict):
                self.last_usage = {
                    "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                    "completion_tokens": int(usage.get("completion_tokens") or 0),
                    "total_tokens": int(usage.get("total_tokens") or 0),
                }
                ContextBudgetManager.record_usage(
                    request_id=str(result.get("id") or "openai_compat"),
                    project_id=None,
                    provider_id=self.provider_id,
                    model_id=self.model,
                    input_tokens=self.last_usage["prompt_tokens"],
                    output_tokens=self.last_usage["completion_tokens"],
                    source="actual",
                )
            content = result["choices"][0]["message"]["content"]

            if not isinstance(content, str) or not content.strip():
                raise ValueError("Provider returned empty message content.")

            return extract_json_object(content)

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
                f"{self.provider_name} generated an invalid review result: {exc}"
            ) from exc

    async def check_capability(self) -> Dict[str, Any]:
        """Verifies live connection and JSON generation capability."""
        try:
            data = await self._chat_json(
                'Return ONLY valid JSON: {"ok": true}',
                "Verify capability.",
            )
            ok = bool(data.get("ok", True)) if isinstance(data, dict) else False
            return {
                "provider_id": self.provider_id,
                "model_id": self.model,
                "is_local": False,
                "ok": ok,
                "usage": self.last_usage,
            }
        except Exception as exc:
            return {
                "provider_id": self.provider_id,
                "model_id": self.model,
                "is_local": False,
                "ok": False,
                "error": str(exc),
            }
