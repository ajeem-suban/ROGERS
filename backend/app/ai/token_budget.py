"""Provider-aware Context & Token Budget Manager for ROGERS 2.0.

Responsibilities:
- Estimates input token usage conservatively before requests are sent (never assumes chars == tokens).
- Clearly labels whether token counts are 'estimated' or 'actual' (from provider usage responses).
- Reserves output-token capacity and safety margin per provider/model.
- Reduces unnecessary context without silently truncating essential requirements or source code.
- Tracks token usage per request, mission, and model.
- Suggests task splitting when a request still exceeds known provider budgets.
"""

from __future__ import annotations

import json
import math
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional, Tuple

TokenSource = Literal["estimated", "actual"]


def estimate_tokens(text: Any) -> int:
    """Conservative heuristic token estimator (~3.3 chars/token for code/JSON, + overhead).

    Explicitly NOT exact; always labeled as 'estimated' in budget reports.
    """
    if text is None:
        return 0
    if not isinstance(text, str):
        try:
            text = json.dumps(text, ensure_ascii=False)
        except Exception:
            text = str(text)
    if not text:
        return 0
    # Code and JSON typically tokenize denser than prose (~3.2-3.5 chars/token).
    # Use a conservative divisor (3.2) plus small framing overhead.
    return max(1, math.ceil(len(text) / 3.2) + 4)


@dataclass(frozen=True)
class BudgetEvaluation:
    allowed: bool
    estimated_input_tokens: int
    reserved_output_tokens: int
    safety_margin_tokens: int
    total_estimated_tokens: int
    effective_budget_tokens: Optional[int]
    limit_source: str
    token_count_source: TokenSource = "estimated"
    needs_compaction: bool = False
    needs_task_split: bool = False
    reason: str = ""


@dataclass
class TokenUsageRecord:
    request_id: str
    project_id: Optional[str]
    provider_id: str
    model_id: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    source: TokenSource
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ContextBudgetManager:
    """Tracks and enforces provider-aware token budgets across missions."""

    _lock = threading.RLock()
    _usage_log: List[TokenUsageRecord] = []
    _max_log_entries = 1000

    DEFAULT_OUTPUT_RESERVATION = 1500
    DEFAULT_SAFETY_MARGIN_RATIO = 0.12
    MIN_SAFETY_MARGIN = 256
    COLD_START_DEFAULT_BUDGET_TOKENS = 12000

    @classmethod
    def evaluate_request(
        cls,
        *,
        system_prompt: str,
        user_prompt: str,
        context_window: Optional[int] = None,
        tokens_per_minute: Optional[int] = None,
        input_tokens_per_minute: Optional[int] = None,
        remaining_tokens: Optional[int] = None,
        reserved_output_tokens: Optional[int] = None,
        safety_margin_ratio: Optional[float] = None,
    ) -> BudgetEvaluation:
        est_input = estimate_tokens(system_prompt) + estimate_tokens(user_prompt)
        out_reserve = reserved_output_tokens if reserved_output_tokens is not None else cls.DEFAULT_OUTPUT_RESERVATION
        ratio = safety_margin_ratio if safety_margin_ratio is not None else cls.DEFAULT_SAFETY_MARGIN_RATIO

        # Determine the tightest known budget (unknown limits remain None).
        candidates: List[Tuple[int, str]] = []
        if isinstance(context_window, int) and context_window > 0:
            candidates.append((context_window, "context_window"))
        if isinstance(tokens_per_minute, int) and tokens_per_minute > 0:
            candidates.append((tokens_per_minute, "tokens_per_minute"))
        if isinstance(input_tokens_per_minute, int) and input_tokens_per_minute > 0:
            candidates.append((input_tokens_per_minute + out_reserve, "input_tokens_per_minute"))
        if isinstance(remaining_tokens, int) and remaining_tokens >= 0:
            candidates.append((remaining_tokens, "remaining_tokens"))

        if not candidates:
            # Never treat unknown limits as unlimited; apply configurable conservative cold-start budget.
            cold_budget = cls.COLD_START_DEFAULT_BUDGET_TOKENS
            margin = max(cls.MIN_SAFETY_MARGIN, int(cold_budget * ratio))
            adjusted_out = min(out_reserve, max(256, cold_budget // 3))
            total_needed = est_input + adjusted_out + margin
            allowed = total_needed <= cold_budget
            return BudgetEvaluation(
                allowed=allowed,
                estimated_input_tokens=est_input,
                reserved_output_tokens=adjusted_out,
                safety_margin_tokens=margin,
                total_estimated_tokens=total_needed,
                effective_budget_tokens=cold_budget,
                limit_source="conservative_cold_start",
                token_count_source="estimated",
                needs_compaction=not allowed,
                needs_task_split=est_input > int(cold_budget * 0.7),
                reason=(
                    f"Provider limits unknown; within conservative cold-start budget ({total_needed} <= {cold_budget}, estimated)."
                    if allowed
                    else f"Provider limits unknown; request ({total_needed} tokens, estimated) exceeds conservative cold-start budget ({cold_budget})."
                ),
            )

        effective_budget, limit_source = min(candidates, key=lambda c: c[0])
        margin = max(cls.MIN_SAFETY_MARGIN, int(effective_budget * ratio))
        # Clamp output reservation if budget itself is small so we don't starve input unnecessarily
        adjusted_out = min(out_reserve, max(256, effective_budget // 3))
        total_needed = est_input + adjusted_out + margin

        if total_needed <= effective_budget:
            return BudgetEvaluation(
                allowed=True,
                estimated_input_tokens=est_input,
                reserved_output_tokens=adjusted_out,
                safety_margin_tokens=margin,
                total_estimated_tokens=total_needed,
                effective_budget_tokens=effective_budget,
                limit_source=limit_source,
                token_count_source="estimated",
                reason=f"Within {limit_source} budget ({total_needed} <= {effective_budget} tokens, estimated).",
            )

        # Distinguish recoverable over-budget (compaction) vs task-too-large-even-alone (split)
        needs_split = est_input > max(512, int(effective_budget * 0.7))
        return BudgetEvaluation(
            allowed=False,
            estimated_input_tokens=est_input,
            reserved_output_tokens=adjusted_out,
            safety_margin_tokens=margin,
            total_estimated_tokens=total_needed,
            effective_budget_tokens=effective_budget,
            limit_source=limit_source,
            token_count_source="estimated",
            needs_compaction=True,
            needs_task_split=needs_split,
            reason=(
                f"Estimated request ({total_needed} tokens incl. {adjusted_out} output reserve & "
                f"{margin} safety margin) exceeds {limit_source} budget ({effective_budget} tokens)."
            ),
        )

    @classmethod
    def compact_developer_context(
        cls,
        context: Dict[str, Any],
        relevant_files: Dict[str, str],
        *,
        max_total_tokens: int,
        priority_paths: Optional[List[str]] = None,
    ) -> Tuple[Dict[str, Any], Dict[str, str], Dict[str, Any]]:
        """Reduces non-essential context while preserving requirements and acceptance criteria.

        Returns (compacted_context, selected_files, compaction_report).
        Never silently drops requirements or task acceptance criteria.
        """
        report: Dict[str, Any] = {
            "compacted": False,
            "dropped_files": [],
            "dropped_fields": [],
            "needs_task_split": False,
            "original_estimated_tokens": estimate_tokens(context) + estimate_tokens(relevant_files),
        }

        if report["original_estimated_tokens"] <= max_total_tokens:
            report["final_estimated_tokens"] = report["original_estimated_tokens"]
            return context, relevant_files, report

        new_ctx = dict(context)
        new_files = dict(relevant_files)
        report["compacted"] = True

        # Step 1: Trim verbose file_structure list (keep summary count)
        if isinstance(new_ctx.get("file_structure"), list) and len(new_ctx["file_structure"]) > 25:
            total = len(new_ctx["file_structure"])
            new_ctx["file_structure"] = new_ctx["file_structure"][:25]
            new_ctx["file_structure_truncated_note"] = f"Showing 25 of {total} workspace files."
            report["dropped_fields"].append("file_structure_overflow")

        # Step 2: Keep only the most recent repair attempt summary
        if isinstance(new_ctx.get("repair_history"), list) and len(new_ctx["repair_history"]) > 1:
            new_ctx["repair_history"] = new_ctx["repair_history"][-1:]
            report["dropped_fields"].append("older_repair_history")

        # Step 3: Drop lowest-priority source files until within budget (never drop requirements)
        priority_set = set(priority_paths or [])
        file_order = sorted(
            new_files.keys(),
            key=lambda p: (1 if p in priority_set else 0, len(new_files[p])),
            reverse=False,
        )
        # Remove largest non-priority files first
        removable = sorted(
            [p for p in file_order if p not in priority_set],
            key=lambda p: -len(new_files[p]),
        )
        for path in removable:
            if estimate_tokens(new_ctx) + estimate_tokens(new_files) <= max_total_tokens:
                break
            del new_files[path]
            report["dropped_files"].append(path)

        final_est = estimate_tokens(new_ctx) + estimate_tokens(new_files)
        report["final_estimated_tokens"] = final_est
        if final_est > max_total_tokens:
            report["needs_task_split"] = True
        return new_ctx, new_files, report

    @classmethod
    def split_oversized_task(
        cls,
        task_title: str,
        task_description: str,
        relevant_files: Dict[str, str],
        max_files_per_chunk: int = 3,
    ) -> List[Dict[str, Any]]:
        """Divides an oversized task into smaller implementation units by file group."""
        paths = list(relevant_files.keys())
        if not paths:
            return [
                {
                    "subtask_index": 1,
                    "subtask_total": 1,
                    "title": task_title,
                    "description": task_description,
                    "file_paths": [],
                }
            ]
        chunks = [paths[i : i + max_files_per_chunk] for i in range(0, len(paths), max_files_per_chunk)]
        total = len(chunks)
        return [
            {
                "subtask_index": idx + 1,
                "subtask_total": total,
                "title": f"{task_title} (Part {idx + 1}/{total})",
                "description": (
                    f"{task_description}\n\n"
                    f"Focus ONLY on these files for Part {idx + 1} of {total}: {', '.join(chunk)}."
                ),
                "file_paths": chunk,
            }
            for idx, chunk in enumerate(chunks)
        ]

    @classmethod
    def record_usage(
        cls,
        *,
        request_id: str,
        project_id: Optional[str],
        provider_id: str,
        model_id: str,
        input_tokens: int,
        output_tokens: int,
        source: TokenSource = "actual",
    ) -> TokenUsageRecord:
        rec = TokenUsageRecord(
            request_id=request_id,
            project_id=project_id,
            provider_id=provider_id,
            model_id=model_id,
            input_tokens=max(0, int(input_tokens)),
            output_tokens=max(0, int(output_tokens)),
            total_tokens=max(0, int(input_tokens)) + max(0, int(output_tokens)),
            source=source,
        )
        with cls._lock:
            cls._usage_log.append(rec)
            if len(cls._usage_log) > cls._max_log_entries:
                cls._usage_log = cls._usage_log[-cls._max_log_entries :]
        return rec

    @classmethod
    def get_usage_summary(
        cls,
        *,
        project_id: Optional[str] = None,
        provider_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        with cls._lock:
            rows = [
                r
                for r in cls._usage_log
                if (project_id is None or r.project_id == project_id)
                and (provider_id is None or r.provider_id == provider_id)
            ]
        return {
            "requests": len(rows),
            "input_tokens": sum(r.input_tokens for r in rows),
            "output_tokens": sum(r.output_tokens for r in rows),
            "total_tokens": sum(r.total_tokens for r in rows),
            "actual_records": sum(1 for r in rows if r.source == "actual"),
            "estimated_records": sum(1 for r in rows if r.source == "estimated"),
        }
