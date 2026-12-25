"""ROGERS Central AI Communication Manager — coordinates all AI-to-AI handoffs."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from ..models import Blueprint, Project
from ..implementation.models import ImplementationProposal, FailureAnalysis, ReviewResult
from ..providers.base import AIProvider
from ..providers.ollama_provider import OllamaProvider
from ..providers.resolver import (
    CLOUD_INFERENCE_PROVIDERS,
    ProviderConfigurationError,
    get_user_ai_provider,
    resolve_provider,
)
from ..security.stores import PreferencesStore
from ..storage import ProjectStorage
from .context_manager import ProjectContextManager
from .model_router import DynamicModelRouter, ModelCandidate
from .rate_limits import ProviderRateLimitManager
from .token_budget import ContextBudgetManager, estimate_tokens
from .models import (
    AICommunicationRecord,
    AIRole,
    AITaskRequest,
    AITaskResponse,
    AITeamConfig,
    CORE_ROLES,
    OperatingMode,
    RoleAssignment,
    TeamValidationResult,
)

logger = logging.getLogger("rogers.ai.communication_manager")


class AICommunicationError(Exception):
    """Base error for AI Communication Manager failures."""


class OperatingModeViolationError(AICommunicationError):
    """Raised when an operation violates Local, Online, or Hybrid operating mode rules."""


class TeamConfigurationError(AICommunicationError):
    """Raised when the AI team configuration is incomplete or fails validation."""


class ROGERSAICommunicationManager:
    """
    Central coordinator for all AI-to-AI communication in ROGERS.
    Enforces operating mode rules, role assignments, structured schemas,
    privacy policies, sequential local model memory management, and audit history.
    """

    _last_local_model: Optional[str] = None
    _local_exec_lock: Optional[asyncio.Lock] = None

    @classmethod
    def _get_local_lock(cls) -> asyncio.Lock:
        if cls._local_exec_lock is None:
            cls._local_exec_lock = asyncio.Lock()
        return cls._local_exec_lock

    def __init__(
        self,
        override_provider: Optional[AIProvider] = None,
        team_config: Optional[AITeamConfig] = None,
    ):
        self.override_provider = override_provider
        self._explicit_team_config = team_config

    @staticmethod
    def _is_local_provider(provider_id: str) -> bool:
        return provider_id.strip().lower() in ("ollama", "builtin-expert")

    @staticmethod
    def get_effective_team_config(
        project: Optional[Project] = None,
        user_id: Optional[str] = None,
        explicit_config: Optional[AITeamConfig] = None,
    ) -> Optional[AITeamConfig]:
        """
        Resolves AITeamConfig from explicit arg -> project override -> user preferences.
        Returns None if no multi-AI team has been configured yet (preserving legacy single-provider behavior).
        """
        if explicit_config is not None:
            return explicit_config
        if project is not None and getattr(project, "ai_team_config", None):
            try:
                return AITeamConfig.model_validate(project.ai_team_config)
            except Exception as exc:
                logger.warning(f"Invalid project ai_team_config ignored: {exc}")
        uid = user_id or (project.owner_user_id if project else None)
        if uid:
            prefs = PreferencesStore.get_for_user(uid)
            raw_team = getattr(prefs, "ai_team", None)
            if raw_team:
                try:
                    return AITeamConfig.model_validate(raw_team)
                except Exception as exc:
                    logger.warning(f"Invalid user ai_team preference ignored: {exc}")
        return None

    @classmethod
    def validate_team_config(
        cls,
        team: AITeamConfig,
        require_verified: bool = False,
    ) -> TeamValidationResult:
        """
        Validates Operating Mode rules and role assignments without making network calls.
        """
        errors: List[str] = []
        warnings: List[str] = []
        role_statuses: Dict[str, Dict[str, Any]] = {}

        mode: OperatingMode = team.operating_mode
        core_assignments: List[RoleAssignment] = []

        for role in CORE_ROLES:
            assignment = team.roles.get(role)
            if not assignment or not assignment.enabled:
                errors.append(f"Mandatory role '{role}' is not assigned.")
                continue
            core_assignments.append(assignment)
            role_statuses[role] = {
                "provider_id": assignment.provider_id,
                "model_id": assignment.model_id,
                "is_local": cls._is_local_provider(assignment.provider_id),
                "verified": assignment.verified,
                "verification_error": assignment.verification_error,
            }

        all_enabled = [a for a in team.roles.values() if a.enabled]
        distinct_models = {
            a.model_id.strip().lower()
            for a in core_assignments
            if a.model_id and a.model_id.strip()
        }
        distinct_pairs = {
            (a.provider_id.strip().lower(), a.model_id.strip().lower())
            for a in core_assignments
        }

        local_count = sum(1 for a in all_enabled if a.provider_id.strip().lower() == "ollama")
        builtin_count = sum(1 for a in all_enabled if a.provider_id.strip().lower() == "builtin-expert")
        cloud_count = sum(1 for a in all_enabled if a.provider_id.strip().lower() in CLOUD_INFERENCE_PROVIDERS)

        if mode == "local":
            for a in all_enabled:
                pid = a.provider_id.strip().lower()
                if pid in CLOUD_INFERENCE_PROVIDERS or not cls._is_local_provider(pid):
                    errors.append(
                        f"LOCAL mode forbids cloud provider '{a.provider_id}' on role '{a.role}'."
                    )
            if builtin_count > 0:
                warnings.append(
                    "Role(s) assigned to builtin-expert demonstration provider instead of live Ollama."
                )

        elif mode == "online":
            for a in all_enabled:
                pid = a.provider_id.strip().lower()
                if pid not in CLOUD_INFERENCE_PROVIDERS:
                    errors.append(
                        f"ONLINE mode requires cloud providers only; '{a.provider_id}' on role '{a.role}' is not permitted."
                    )
            if len(core_assignments) == 3 and (len(distinct_models) < 3 or len(distinct_pairs) < 3):
                errors.append(
                    "ONLINE mode requires at least 3 DISTINCT model identifiers across Architect, Developer, and Reviewer."
                )
            if require_verified:
                for a in core_assignments:
                    if not a.verified:
                        errors.append(
                            f"ONLINE mode requires verified capability for '{a.role}' ({a.provider_id}/{a.model_id})."
                        )

        elif mode == "hybrid":
            for a in all_enabled:
                pid = a.provider_id.strip().lower()
                if pid not in CLOUD_INFERENCE_PROVIDERS and pid != "ollama":
                    errors.append(
                        f"HYBRID mode requires Ollama or supported cloud providers; '{a.provider_id}' on role '{a.role}' is not permitted."
                    )
            if len(core_assignments) == 3 and (len(distinct_models) < 3 or len(distinct_pairs) < 3):
                errors.append(
                    "HYBRID mode requires at least 3 DISTINCT model identifiers across Architect, Developer, and Reviewer."
                )
            if local_count < 1:
                errors.append("HYBRID mode requires at least 1 local Ollama model in the team.")
            if cloud_count < 1:
                errors.append("HYBRID mode requires at least 1 online cloud model in the team.")
            if require_verified:
                for a in core_assignments:
                    if not a.verified:
                        errors.append(
                            f"HYBRID mode requires verified capability for '{a.role}' ({a.provider_id}/{a.model_id})."
                        )

        # Explicitly ignore any Ollama model_id lingering on a cloud provider
        for a in all_enabled:
            pid = a.provider_id.strip().lower()
            mid = (a.model_id or "").strip().lower()
            if pid in CLOUD_INFERENCE_PROVIDERS and (":" in mid and not mid.startswith("@cf/")):
                # Ollama tags use name:tag format (e.g. qwen3:4b, llama3.2:3b)
                if not any(tag_ok in mid for tag_ok in ("free", "beta", "latest", "exacto", "nitro", "floor", "extended", "thinking")):
                    errors.append(
                        f"Role '{a.role}' uses cloud provider '{a.provider_id}' with what appears to be a local Ollama model tag '{a.model_id}'. Select a valid {a.provider_id} model."
                    )

        return TeamValidationResult(
            valid=len(errors) == 0,
            operating_mode=mode,
            distinct_models_count=len(distinct_models),
            local_models_count=local_count,
            cloud_models_count=cloud_count,
            errors=errors,
            warnings=warnings,
            role_statuses=role_statuses,
        )

    @classmethod
    async def verify_team_capabilities(
        cls,
        team: AITeamConfig,
        user_id: Optional[str] = None,
        allow_env_fallback: bool = True,
    ) -> Tuple[AITeamConfig, TeamValidationResult]:
        """
        Runs live connection and capability checks on all enabled role assignments.
        Updates `verified`, `last_verified_at`, and `verification_error` on each role.
        Online Mode NEVER contacts Ollama.
        """
        now = datetime.now(timezone.utc).isoformat()
        for role_key, assignment in team.roles.items():
            if not assignment.enabled:
                continue
            pid = assignment.provider_id.strip().lower()
            if team.operating_mode == "online" and pid == "ollama":
                assignment.is_local = True
                assignment.verified = False
                assignment.last_verified_at = now
                assignment.verification_error = (
                    "ONLINE mode does not use Ollama. Assign a cloud provider to this role."
                )
                continue
            try:
                provider = resolve_provider(
                    provider_id=assignment.provider_id,
                    model=assignment.model_id,
                    user_id=user_id,
                    allow_env_fallback=allow_env_fallback,
                    num_ctx=team.num_ctx,
                )
                cap = await provider.check_capability()
                assignment.is_local = provider.is_local
                assignment.verified = bool(cap.get("ok"))
                assignment.last_verified_at = now
                assignment.verification_error = None if assignment.verified else str(cap.get("error") or "Capability check failed.")
            except Exception as exc:
                assignment.verified = False
                assignment.last_verified_at = now
                assignment.verification_error = str(exc)

        validation = cls.validate_team_config(team, require_verified=(team.operating_mode in ("online", "hybrid")))
        return team, validation

    def _resolve_role_provider(
        self,
        role: AIRole,
        project: Optional[Project],
        team: Optional[AITeamConfig],
        user_id: Optional[str],
        estimated_input_tokens: int = 0,
    ) -> Tuple[AIProvider, OperatingMode, Optional[RoleAssignment]]:
        if self.override_provider is not None:
            mode: OperatingMode = "local" if getattr(self.override_provider, "is_local", False) else "online"
            return self.override_provider, mode, None

        if team is not None:
            validation = self.validate_team_config(
                team,
                require_verified=(team.operating_mode == "online"),
            )
            if not validation.valid:
                raise TeamConfigurationError("; ".join(validation.errors))

            assignment = team.roles.get(role)
            if not assignment and role == "repair":
                assignment = team.roles.get("developer")
            if not assignment and role in ("researcher", "documentation"):
                assignment = team.roles.get("architect")
            if not assignment and role in ("security", "tester"):
                assignment = team.roles.get("reviewer")

            if not assignment or not assignment.enabled:
                raise TeamConfigurationError(f"No enabled AI model assigned for role '{role}'.")

            pid = assignment.provider_id.strip().lower()
            if team.operating_mode == "local" and pid in CLOUD_INFERENCE_PROVIDERS:
                raise OperatingModeViolationError(
                    f"Blocked cloud request to '{pid}' in LOCAL operating mode."
                )
            if team.operating_mode == "online" and pid not in CLOUD_INFERENCE_PROVIDERS:
                raise OperatingModeViolationError(
                    f"Blocked non-cloud provider '{pid}' in ONLINE operating mode."
                )

            # Build explicitly configured candidate list (never silently switches against mode/config)
            candidates: List[ModelCandidate] = [
                ModelCandidate(
                    provider_id=pid,
                    model_id=assignment.model_id,
                    is_local=self._is_local_provider(pid),
                    verified=bool(assignment.verified),
                    priority=10,
                )
            ]
            if assignment.fallback_provider_id and assignment.fallback_model_id:
                fb_pid = assignment.fallback_provider_id.strip().lower()
                candidates.append(
                    ModelCandidate(
                        provider_id=fb_pid,
                        model_id=assignment.fallback_model_id,
                        is_local=self._is_local_provider(fb_pid),
                        verified=False,
                        priority=5,
                    )
                )

            decision = DynamicModelRouter.select_model(
                mode=team.operating_mode,
                candidates=candidates,
                estimated_input_tokens=estimated_input_tokens,
                task_label=f"{role} task",
                user_id=user_id,
            )
            if decision.selected is None:
                raise AICommunicationError(decision.reason)

            logger.info(f"[DynamicModelRouter] {decision.reason}")
            chosen = decision.selected
            provider = resolve_provider(
                provider_id=chosen.provider_id,
                model=chosen.model_id,
                user_id=user_id,
                allow_env_fallback=(user_id is None),
                num_ctx=team.num_ctx,
            )
            return provider, team.operating_mode, assignment

        # Legacy single-provider resolution (backwards compatible)
        provider = get_user_ai_provider(user_id)
        inferred_mode: OperatingMode = "local" if (provider.is_local or provider.provider_id == "builtin-expert") else "online"
        return provider, inferred_mode, None

    def _enforce_hybrid_privacy(
        self,
        provider: AIProvider,
        mode: OperatingMode,
        team: Optional[AITeamConfig],
        context: Dict[str, Any],
        has_source_code: bool,
        has_test_output: bool,
    ) -> Dict[str, Any]:
        if getattr(provider, "is_local", False) or getattr(provider, "provider_id", "") == "builtin-expert":
            return context
        if not team:
            return ProjectContextManager.sanitize_for_cloud(context, redact=True)

        policy = team.privacy
        if mode == "hybrid":
            if has_source_code and not policy.allow_cloud_source_code:
                raise OperatingModeViolationError(
                    f"Hybrid privacy policy blocks sending source code to cloud provider '{provider.provider_id}'."
                )
            if has_test_output and not policy.allow_cloud_test_output:
                raise OperatingModeViolationError(
                    f"Hybrid privacy policy blocks sending test output to cloud provider '{provider.provider_id}'."
                )

        return ProjectContextManager.sanitize_for_cloud(
            context,
            allow_source_code=policy.allow_cloud_source_code,
            allow_requirements=policy.allow_cloud_requirements,
            allow_test_output=policy.allow_cloud_test_output,
            redact=policy.redact_secrets_before_cloud,
        )

    async def _prepare_local_model(self, provider: AIProvider, team: Optional[AITeamConfig]) -> None:
        """Unloads previous Ollama model before loading a different one on constrained hardware."""
        if not isinstance(provider, OllamaProvider):
            return
        unload_enabled = team.sequential_local_unload if team else True
        if not unload_enabled:
            return
        prev = ROGERSAICommunicationManager._last_local_model
        if prev and prev != provider.model:
            try:
                prev_client = OllamaProvider(base_url=provider.base_url, model=prev)
                await prev_client.unload_model()
            except Exception as exc:
                logger.warning(f"Failed to unload previous Ollama model '{prev}': {exc}")
        ROGERSAICommunicationManager._last_local_model = provider.model

    def _record_communication(
        self,
        project: Optional[Project],
        response: AITaskResponse,
        summary: str,
        input_refs: List[str],
    ) -> None:
        if project is None:
            return
        record = AICommunicationRecord(
            request_id=response.request_id,
            project_id=response.project_id,
            task_id=response.task_id,
            assigned_role=response.assigned_role,
            provider_id=response.provider_id,
            model_id=response.model_id,
            operating_mode=response.operating_mode,
            required_output_format="",
            input_artifact_references=input_refs,
            execution_status=response.execution_status,
            summary=summary[:400],
            error_details=response.error_details,
            usage=response.usage,
            duration_ms=response.duration_ms,
            handed_off_to=response.handed_off_to,
            timestamp=response.timestamp,
        )
        history = list(getattr(project, "ai_communications", []) or [])
        history.append(record.model_dump())
        project.ai_communications = history[-200:]
        try:
            ProjectStorage.save(project)
        except Exception as exc:
            logger.warning(f"Failed to persist AI communication record: {exc}")

    async def dispatch_role_task(
        self,
        *,
        project: Optional[Project],
        role: AIRole,
        task_id: str,
        instructions: str,
        required_output_format: str,
        invoke_fn,
        relevant_context: Optional[Dict[str, Any]] = None,
        input_refs: Optional[List[str]] = None,
        handed_off_to: Optional[str] = None,
        has_source_code: bool = False,
        has_test_output: bool = False,
    ) -> Tuple[Any, AITaskResponse]:
        """
        Central execution wrapper for any AI role call.
        Validates mode/role, enforces privacy, manages Ollama memory, handles fallback if permitted,
        and records structured AITaskRequest / AITaskResponse.
        """
        user_id = project.owner_user_id if project else None
        team = self.get_effective_team_config(project=project, user_id=user_id, explicit_config=self._explicit_team_config)
        raw_ctx = relevant_context or {}
        est_input_initial = estimate_tokens(instructions) + estimate_tokens(raw_ctx)

        provider, mode, assignment = self._resolve_role_provider(
            role, project, team, user_id, estimated_input_tokens=est_input_initial
        )

        sanitized_context = self._enforce_hybrid_privacy(
            provider=provider,
            mode=mode,
            team=team,
            context=raw_ctx,
            has_source_code=has_source_code,
            has_test_output=has_test_output,
        )

        # Pre-flight ContextBudgetManager check + automatic compaction before HTTP dispatch
        if user_id:
            try:
                setattr(provider, "_user_id", user_id)
            except Exception:
                pass
        pid_check = getattr(provider, "provider_id", getattr(provider, "name", "custom"))
        mid_check = getattr(provider, "model_id", "default")
        lim_rec = ProviderRateLimitManager.get_record(pid_check, mid_check, user_id=user_id)

        budget_eval = ContextBudgetManager.evaluate_request(
            system_prompt=instructions,
            user_prompt=str(sanitized_context),
            context_window=lim_rec.context_window,
            tokens_per_minute=lim_rec.tokens_per_minute,
            input_tokens_per_minute=lim_rec.input_tokens_per_minute,
            remaining_tokens=lim_rec.current_remaining_tokens,
        )
        if not budget_eval.allowed and budget_eval.effective_budget_tokens is not None:
            max_ctx_tokens = max(
                256,
                budget_eval.effective_budget_tokens
                - budget_eval.reserved_output_tokens
                - budget_eval.safety_margin_tokens,
            )
            rel_files = sanitized_context.get("relevant_files")
            if isinstance(rel_files, dict) and rel_files:
                ctx_copy = {k: v for k, v in sanitized_context.items() if k != "relevant_files"}
                comp_ctx, comp_files, comp_report = ContextBudgetManager.compact_developer_context(
                    ctx_copy,
                    rel_files,
                    max_total_tokens=max_ctx_tokens,
                    priority_paths=input_refs or [],
                )
                comp_ctx["relevant_files"] = comp_files
                sanitized_context = comp_ctx
                logger.info(
                    f"[ContextBudgetManager] Compacted context for {pid_check}/{mid_check}: "
                    f"{comp_report['original_estimated_tokens']} -> {comp_report['final_estimated_tokens']} tokens "
                    f"(dropped {len(comp_report['dropped_files'])} non-priority file(s))."
                )
                # Re-evaluate after compaction; refuse dispatch if still over budget
                budget_eval = ContextBudgetManager.evaluate_request(
                    system_prompt=instructions,
                    user_prompt=str(sanitized_context),
                    context_window=lim_rec.context_window,
                    tokens_per_minute=lim_rec.tokens_per_minute,
                    input_tokens_per_minute=lim_rec.input_tokens_per_minute,
                    remaining_tokens=lim_rec.current_remaining_tokens,
                )
            if not budget_eval.allowed:
                raise AICommunicationError(
                    f"Request blocked before dispatch to {pid_check}/{mid_check}: {budget_eval.reason} "
                    "Reduce task scope, split oversized implementation work, or wait for TPM reset."
                )

        req = AITaskRequest(
            request_id=str(uuid.uuid4()),
            project_id=project.id if project else "ephemeral",
            task_id=task_id,
            assigned_role=role,
            provider_id=getattr(provider, "provider_id", getattr(provider, "name", "custom")),
            model_id=getattr(provider, "model_id", "default"),
            operating_mode=mode,
            task_instructions=instructions,
            relevant_context=sanitized_context,
            required_output_format=required_output_format,
            input_artifact_references=input_refs or [],
        )

        start = time.monotonic()
        try:
            if isinstance(provider, OllamaProvider):
                async with self._get_local_lock():
                    await self._prepare_local_model(provider, team)
                    result = await invoke_fn(provider, sanitized_context)
            else:
                result = await invoke_fn(provider, sanitized_context)

            duration_ms = int((time.monotonic() - start) * 1000)
            pid_val = getattr(provider, "provider_id", getattr(provider, "name", "custom"))
            mid_val = getattr(provider, "model_id", "default")
            actual_usage = getattr(provider, "last_usage", None)
            if isinstance(actual_usage, dict):
                ContextBudgetManager.record_usage(
                    request_id=req.request_id,
                    project_id=project.id if project else None,
                    provider_id=pid_val,
                    model_id=mid_val,
                    input_tokens=int(actual_usage.get("prompt_tokens") or 0),
                    output_tokens=int(actual_usage.get("completion_tokens") or 0),
                    source="actual",
                )
            else:
                ContextBudgetManager.record_usage(
                    request_id=req.request_id,
                    project_id=project.id if project else None,
                    provider_id=pid_val,
                    model_id=mid_val,
                    input_tokens=budget_eval.estimated_input_tokens,
                    output_tokens=0,
                    source="estimated",
                )
            resp = AITaskResponse(
                request_id=req.request_id,
                project_id=req.project_id,
                task_id=req.task_id,
                assigned_role=role,
                provider_id=pid_val,
                model_id=mid_val,
                operating_mode=mode,
                execution_status="completed",
                output_artifacts={"type": required_output_format},
                usage=getattr(provider, "last_usage", None),
                duration_ms=duration_ms,
                handed_off_to=handed_off_to,
            )
            self._record_communication(
                project,
                resp,
                summary=f"{role} ({pid_val}/{mid_val}) produced {required_output_format}",
                input_refs=req.input_artifact_references,
            )
            return result, resp

        except Exception as primary_exc:
            # Controlled fallback ONLY if explicitly configured on RoleAssignment AND permitted by mode
            if (
                assignment
                and assignment.fallback_provider_id
                and assignment.fallback_model_id
                and self.override_provider is None
            ):
                fb_pid = assignment.fallback_provider_id.strip().lower()
                mode_allows_fb = (
                    (mode == "local" and fb_pid == "ollama")
                    or (mode == "online" and fb_pid in CLOUD_INFERENCE_PROVIDERS)
                    or (mode == "hybrid" and (fb_pid == "ollama" or fb_pid in CLOUD_INFERENCE_PROVIDERS))
                )
                if mode_allows_fb:
                    try:
                        fb_provider = resolve_provider(
                            provider_id=fb_pid,
                            model=assignment.fallback_model_id,
                            user_id=user_id,
                            allow_env_fallback=(user_id is None),
                            num_ctx=team.num_ctx if team else None,
                        )
                        fb_context = self._enforce_hybrid_privacy(
                            provider=fb_provider,
                            mode=mode,
                            team=team,
                            context=relevant_context or {},
                            has_source_code=has_source_code,
                            has_test_output=has_test_output,
                        )
                        result = await invoke_fn(fb_provider, fb_context)
                        duration_ms = int((time.monotonic() - start) * 1000)
                        resp = AITaskResponse(
                            request_id=req.request_id,
                            project_id=req.project_id,
                            task_id=req.task_id,
                            assigned_role=role,
                            provider_id=fb_provider.provider_id,
                            model_id=fb_provider.model_id,
                            operating_mode=mode,
                            execution_status="completed",
                            error_details=f"Primary {provider.provider_id}/{provider.model_id} failed ({primary_exc}); used configured fallback.",
                            output_artifacts={"type": required_output_format},
                            usage=fb_provider.last_usage,
                            duration_ms=duration_ms,
                            handed_off_to=handed_off_to,
                        )
                        self._record_communication(
                            project,
                            resp,
                            summary=f"{role} fallback ({fb_provider.provider_id}/{fb_provider.model_id}) produced {required_output_format}",
                            input_refs=req.input_artifact_references,
                        )
                        return result, resp
                    except Exception as fb_exc:
                        logger.warning(f"Fallback provider '{fb_pid}' also failed: {fb_exc}")

            duration_ms = int((time.monotonic() - start) * 1000)
            status_val = "timeout" if "timed out" in str(primary_exc).lower() else "failed"
            err_resp = AITaskResponse(
                request_id=req.request_id,
                project_id=req.project_id,
                task_id=req.task_id,
                assigned_role=role,
                provider_id=provider.provider_id,
                model_id=provider.model_id,
                operating_mode=mode,
                execution_status=status_val,
                error_details=str(primary_exc),
                duration_ms=duration_ms,
                handed_off_to=handed_off_to,
            )
            self._record_communication(
                project,
                err_resp,
                summary=f"{role} ({provider.provider_id}/{provider.model_id}) failed: {primary_exc}",
                input_refs=req.input_artifact_references,
            )
            raise

    async def request_blueprint(
        self,
        project: Optional[Project],
        project_name: str,
        project_idea: str,
        task_id: str = "blueprint",
    ) -> Blueprint:
        bp, _ = await self.dispatch_role_task(
            project=project,
            role="architect",
            task_id=task_id,
            instructions=f"Generate structured technical Blueprint for {project_name}",
            required_output_format="Blueprint",
            relevant_context={"project_name": project_name, "project_idea": project_idea},
            handed_off_to="developer",
            invoke_fn=lambda p, ctx: p.generate_blueprint(
                ctx.get("project_name", project_name),
                ctx.get("project_idea", project_idea),
            ),
        )
        return bp

    async def request_implementation(
        self,
        project: Optional[Project],
        task_id: str,
        task_title: str,
        task_description: str,
        project_context: Dict[str, Any],
        relevant_files: Dict[str, str],
    ) -> ImplementationProposal:
        proposal, _ = await self.dispatch_role_task(
            project=project,
            role="developer",
            task_id=task_id,
            instructions=f"Implement task '{task_title}': {task_description}",
            required_output_format="ImplementationProposal",
            relevant_context={"project_context": project_context, "relevant_files": relevant_files},
            input_refs=list(relevant_files.keys()),
            handed_off_to="reviewer",
            has_source_code=bool(relevant_files),
            invoke_fn=lambda p, ctx: p.generate_task_implementation(
                task_title=task_title,
                task_description=task_description,
                project_context=ctx.get("project_context", {}),
                relevant_files=ctx.get("relevant_files", {}),
            ),
        )
        return proposal

    async def request_review(
        self,
        project: Optional[Project],
        task_id: str,
        task_title: str,
        task_description: str,
        project_context: Dict[str, Any],
        proposed_changes: List[Dict[str, Any]],
        relevant_files: Dict[str, str],
    ) -> ReviewResult:
        review, _ = await self.dispatch_role_task(
            project=project,
            role="reviewer",
            task_id=task_id,
            instructions=f"Independently review implementation for '{task_title}'",
            required_output_format="ReviewResult",
            relevant_context={
                "project_context": project_context,
                "proposed_changes": proposed_changes,
                "relevant_files": relevant_files,
            },
            input_refs=[str(c.get("path", "")) for c in proposed_changes],
            handed_off_to="execution_engine",
            has_source_code=True,
            invoke_fn=lambda p, ctx: p.review_implementation(
                task_title=task_title,
                task_description=task_description,
                project_context=ctx.get("project_context", {}),
                proposed_changes=ctx.get("proposed_changes", []),
                relevant_files=ctx.get("relevant_files", {}),
            ),
        )
        return review

    async def request_failure_analysis(
        self,
        project: Optional[Project],
        task_id: str,
        task_title: str,
        task_description: str,
        test_output: str,
        relevant_files: Dict[str, str],
        current_implementation: Optional[ImplementationProposal] = None,
    ) -> FailureAnalysis:
        analysis, _ = await self.dispatch_role_task(
            project=project,
            role="reviewer",
            task_id=task_id,
            instructions=f"Diagnose failure for '{task_title}'",
            required_output_format="FailureAnalysis",
            relevant_context={
                "test_output": test_output,
                "relevant_files": relevant_files,
            },
            input_refs=list(relevant_files.keys()),
            handed_off_to="developer",
            has_source_code=bool(relevant_files),
            has_test_output=bool(test_output),
            invoke_fn=lambda p, ctx: p.analyze_failure(
                task_title=task_title,
                task_description=task_description,
                test_output=ctx.get("test_output", test_output),
                relevant_files=ctx.get("relevant_files", {}),
                current_implementation=current_implementation,
            ),
        )
        return analysis

    async def request_repair(
        self,
        project: Optional[Project],
        task_id: str,
        task_title: str,
        task_description: str,
        failure_analysis: FailureAnalysis,
        test_output: str,
        relevant_files: Dict[str, str],
        attempt: int,
    ) -> ImplementationProposal:
        repair, _ = await self.dispatch_role_task(
            project=project,
            role="repair",
            task_id=task_id,
            instructions=f"Repair '{task_title}' (attempt {attempt}): {failure_analysis.proposed_fix}",
            required_output_format="ImplementationProposal",
            relevant_context={
                "test_output": test_output,
                "relevant_files": relevant_files,
            },
            input_refs=list(relevant_files.keys()),
            handed_off_to="execution_engine",
            has_source_code=bool(relevant_files),
            has_test_output=bool(test_output),
            invoke_fn=lambda p, ctx: p.generate_repair(
                task_title=task_title,
                task_description=task_description,
                failure_analysis=failure_analysis,
                test_output=ctx.get("test_output", test_output),
                relevant_files=ctx.get("relevant_files", {}),
                attempt=attempt,
            ),
        )
        return repair
