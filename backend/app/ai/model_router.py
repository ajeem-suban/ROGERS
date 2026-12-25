"""Dynamic Model Router for ROGERS 2.0.

Selects an eligible configured model based on:
- Operating Mode boundaries (Complete Online never selects Ollama; Complete Local never selects cloud)
- Task complexity & estimated token budget
- Known cooldowns and remaining TPM/RPM from ProviderRateLimitManager
- Transparent human-readable routing explanations
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from .models import OperatingMode
from .rate_limits import ProviderRateLimitManager
from .token_budget import ContextBudgetManager


@dataclass(frozen=True)
class ModelCandidate:
    provider_id: str
    model_id: str
    is_local: bool
    verified: bool = False
    priority: int = 0


@dataclass(frozen=True)
class RoutingDecision:
    selected: Optional[ModelCandidate]
    switched_from: Optional[str]
    reason: str
    rejected_candidates: List[str]


class DynamicModelRouter:
    """Chooses the best eligible configured model without violating user mode rules."""

    @staticmethod
    def _mode_permits(mode: OperatingMode, candidate: ModelCandidate) -> bool:
        pid = candidate.provider_id.strip().lower()
        if mode == "online":
            return pid not in ("ollama", "builtin-expert") and not candidate.is_local
        if mode == "local":
            return pid == "ollama" or candidate.is_local
        # hybrid
        return True

    @classmethod
    def select_model(
        cls,
        *,
        mode: OperatingMode,
        candidates: List[ModelCandidate],
        estimated_input_tokens: int,
        reserved_output_tokens: int = 1500,
        preferred_provider: Optional[str] = None,
        task_label: str = "task execution",
        user_id: Optional[str] = None,
    ) -> RoutingDecision:
        rejected: List[str] = []
        eligible: List[ModelCandidate] = []
        primary_label: Optional[str] = None

        if candidates:
            primary_label = f"{candidates[0].provider_id}/{candidates[0].model_id}"

        for cand in candidates:
            label = f"{cand.provider_id}/{cand.model_id}"
            if not cls._mode_permits(mode, cand):
                rejected.append(f"{label} blocked by {mode.upper()} operating mode")
                continue

            in_cd, secs = ProviderRateLimitManager.is_in_cooldown(cand.provider_id, cand.model_id, user_id=user_id)
            if in_cd:
                rejected.append(f"{label} is temporarily rate-limited ({secs}s cooldown)")
                continue

            lim = ProviderRateLimitManager.get_record(cand.provider_id, cand.model_id, user_id=user_id)
            # Budget compatibility check when limits are known
            budget_eval = ContextBudgetManager.evaluate_request(
                system_prompt="x" * 0,
                user_prompt="x" * int(estimated_input_tokens * 3.2),
                context_window=lim.context_window,
                tokens_per_minute=lim.tokens_per_minute,
                input_tokens_per_minute=lim.input_tokens_per_minute,
                remaining_tokens=lim.current_remaining_tokens,
                reserved_output_tokens=reserved_output_tokens,
            )
            if not budget_eval.allowed:
                rejected.append(f"{label} cannot fit request ({budget_eval.reason})")
                continue

            eligible.append(cand)

        if not eligible:
            return RoutingDecision(
                selected=None,
                switched_from=primary_label,
                reason=f"No eligible configured model available for {task_label}. " + "; ".join(rejected),
                rejected_candidates=rejected,
            )

        # Prefer user-specified provider, then verified, then caller priority
        eligible.sort(
            key=lambda c: (
                0 if (preferred_provider and c.provider_id.lower() == preferred_provider.lower()) else 1,
                0 if c.verified else 1,
                -c.priority,
            )
        )
        chosen = eligible[0]
        chosen_label = f"{chosen.provider_id}/{chosen.model_id}"
        switched = primary_label if (primary_label and primary_label != chosen_label) else None

        if switched:
            reason = (
                f"{switched} is temporarily unavailable or over budget. "
                f"Selected eligible configured model {chosen_label} for {task_label}."
            )
        else:
            reason = (
                f"Selected {chosen_label} for {task_label} because it is available "
                f"within the configured {mode.upper()} mode and token budget."
            )

        return RoutingDecision(
            selected=chosen,
            switched_from=switched,
            reason=reason,
            rejected_candidates=rejected,
        )
