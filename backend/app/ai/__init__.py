"""ROGERS Central AI Communication Manager, Team Configuration, and Context Management."""

from .models import (
    OperatingMode,
    AIRole,
    RoleAssignment,
    HybridPrivacyPolicy,
    AITeamConfig,
    AITaskRequest,
    AITaskResponse,
    AICommunicationRecord,
    TeamValidationResult,
)

__all__ = [
    "OperatingMode",
    "AIRole",
    "RoleAssignment",
    "HybridPrivacyPolicy",
    "AITeamConfig",
    "AITaskRequest",
    "AITaskResponse",
    "AICommunicationRecord",
    "TeamValidationResult",
    "ProjectContextManager",
    "ROGERSAICommunicationManager",
    "AICommunicationError",
    "OperatingModeViolationError",
    "TeamConfigurationError",
]


def __getattr__(name: str):
    """Lazily expose heavy submodules so importing `app.ai.rate_limits` or `app.ai.token_budget`
    never triggers an eager cycle back into `app.providers.resolver`.
    """
    if name == "ProjectContextManager":
        from .context_manager import ProjectContextManager
        return ProjectContextManager
    if name in (
        "ROGERSAICommunicationManager",
        "AICommunicationError",
        "OperatingModeViolationError",
        "TeamConfigurationError",
    ):
        from . import communication_manager as _cm
        return getattr(_cm, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
