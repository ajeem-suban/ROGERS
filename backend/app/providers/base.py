from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from ..models import Blueprint
from ..implementation.models import ImplementationProposal, FailureAnalysis, ReviewResult


class AIProvider(ABC):
    last_usage: Optional[Dict[str, int]] = None

    @property
    @abstractmethod
    def name(self) -> str:
        """Name of the AI provider."""
        pass

    @property
    def provider_id(self) -> str:
        """Canonical provider identifier (e.g. 'ollama', 'openai', 'gemini')."""
        return self.name.split(" ")[0].strip().lower()

    @property
    def model_id(self) -> str:
        """Configured model identifier."""
        return getattr(self, "model", "default")

    @property
    def is_local(self) -> bool:
        """True if inference executes locally without cloud requests."""
        return False

    @property
    def supports_streaming(self) -> bool:
        """True if provider supports streaming responses."""
        return False

    @property
    def capabilities(self) -> List[str]:
        """Supported ROGERS AI capabilities."""
        return [
            "blueprint_generation",
            "task_implementation",
            "failure_analysis",
            "code_repair",
            "code_review",
        ]

    @abstractmethod
    async def generate_blueprint(self, project_name: str, project_idea: str) -> Blueprint:
        """
        Analyze the project idea and return a structured technical Blueprint.
        Must raise an informative exception on failure.
        """
        pass

    @abstractmethod
    async def generate_task_implementation(
        self,
        task_title: str,
        task_description: str,
        project_context: Dict[str, Any],
        relevant_files: Dict[str, str]
    ) -> ImplementationProposal:
        """
        Generates structured file operations (create, modify) to implement a specific development task.
        """
        pass

    @abstractmethod
    async def analyze_failure(
        self,
        task_title: str,
        task_description: str,
        test_output: str,
        relevant_files: Dict[str, str],
        current_implementation: Optional[ImplementationProposal] = None
    ) -> FailureAnalysis:
        """
        Diagnoses test or compilation failures and provides structured root-cause analysis.
        """
        pass

    @abstractmethod
    async def generate_repair(
        self,
        task_title: str,
        task_description: str,
        failure_analysis: FailureAnalysis,
        test_output: str,
        relevant_files: Dict[str, str],
        attempt: int
    ) -> ImplementationProposal:
        """
        Generates targeted file modifications to fix the diagnosed failure.
        """
        pass

    async def review_implementation(
        self,
        task_title: str,
        task_description: str,
        project_context: Dict[str, Any],
        proposed_changes: List[Dict[str, Any]],
        relevant_files: Dict[str, str],
    ) -> ReviewResult:
        """
        Independently reviews generated code for architecture compliance, correctness,
        error handling, security, and API contract adherence.
        """
        raise NotImplementedError(
            f"Provider '{self.name}' does not implement independent code review."
        )

    async def check_capability(self) -> Dict[str, Any]:
        """
        Verifies live connection and minimal generation capability.
        Never claims success without actual verification.
        """
        return {
            "provider_id": self.provider_id,
            "model_id": self.model_id,
            "ok": False,
            "error": f"Capability check not implemented for provider '{self.name}'.",
        }

    async def list_models(self) -> List[str]:
        """Lists available models for this provider where supported."""
        return [self.model_id] if self.model_id else []
