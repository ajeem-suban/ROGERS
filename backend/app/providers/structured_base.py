"""Shared structured JSON generation & validation base for AI providers."""

from __future__ import annotations

import json
from abc import abstractmethod
from typing import Any, Dict, List, Optional

from pydantic import ValidationError

from .base import AIProvider
from .ollama_provider import (
    BLUEPRINT_SYSTEM_PROMPT,
    IMPLEMENTATION_SYSTEM_PROMPT,
    FAILURE_SYSTEM_PROMPT,
    REPAIR_SYSTEM_PROMPT,
    REVIEW_SYSTEM_PROMPT,
)
from ..models import Blueprint
from ..implementation.models import ImplementationProposal, FailureAnalysis, ReviewResult


class StructuredJSONProvider(AIProvider):
    """
    Base class for providers that implement `_chat_json(system_prompt, user_prompt)`.
    Provides uniform schema validation for Blueprint, ImplementationProposal,
    FailureAnalysis, ReviewResult, and capability checking.
    """

    provider_name: str = "AIProvider"
    model: str = "default"

    @abstractmethod
    async def _chat_json(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        pass

    async def generate_blueprint(self, project_name: str, project_idea: str) -> Blueprint:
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
                "model_id": self.model_id,
                "is_local": self.is_local,
                "ok": ok,
                "usage": self.last_usage,
            }
        except Exception as exc:
            return {
                "provider_id": self.provider_id,
                "model_id": self.model_id,
                "is_local": self.is_local,
                "ok": False,
                "error": str(exc),
            }
