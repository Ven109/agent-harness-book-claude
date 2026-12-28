"""Structured plans and the plan tools — Chapter 16.

Consolidated into one module per the companion repo layout: `Plan`, `Step`,
`Postcondition`, `StepStatus`, `PlanHolder`, and the tool factory functions
(`plan_create`, `plan_mark_step_done`, `plan_mark_postcondition`, `plan_show`)
live together because they are a single cohesive unit — the agent only sees
them through the tools, and the checkpointer (Ch 18) serializes them via
`Plan.to_dict()` / `Plan.from_dict()`.

The harness enforces completion in `arun`: a model's final answer is rejected
when `Plan.is_ready_to_finalize()` returns False. That is the specific
mechanism that kills premature finalization.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from ..tools.base import Tool
from ..tools.decorator import tool


class StepStatus(str, Enum):
    """Finite state of a single step."""

    pending = "pending"
    in_progress = "in_progress"
    done = "done"
    blocked = "blocked"


@dataclass
class Step:
    """A single step of a plan.

    Evidence is a free-text string; the harness does not parse it, it only
    requires non-empty evidence for `done`. That friction is what teaches
    the model to produce useful receipts.
    """

    id: str
    description: str
    status: StepStatus = StepStatus.pending
    evidence: str | None = None
    notes: str = ""

    def is_terminal(self) -> bool:
        """True if the step is in a state where the plan can finalize."""
        return self.status in (StepStatus.done, StepStatus.blocked)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "description": self.description,
            "status": self.status.value,
            "evidence": self.evidence,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, d: dict) -> Step:
        return cls(
            id=d["id"],
            description=d["description"],
            status=StepStatus(d.get("status", "pending")),
            evidence=d.get("evidence"),
            notes=d.get("notes", ""),
        )


@dataclass
class Postcondition:
    """A condition that must be true when the plan is declared complete."""

    description: str
    satisfied: bool = False
    evidence: str | None = None

    def to_dict(self) -> dict:
        return {
            "description": self.description,
            "satisfied": self.satisfied,
            "evidence": self.evidence,
        }

    @classmethod
    def from_dict(cls, d: dict) -> Postcondition:
        return cls(
            description=d["description"],
            satisfied=bool(d.get("satisfied", False)),
            evidence=d.get("evidence"),
        )


@dataclass
class Plan:
    """The full plan object. Mutable; lives on a `PlanHolder` so tools can
    mutate it through a shared reference without re-assigning the agent's
    plan attribute on every edit."""

    objective: str
    steps: list[Step] = field(default_factory=list)
    postconditions: list[Postcondition] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    id: str = field(default_factory=lambda: str(uuid4()))

    def all_steps_terminal(self) -> bool:
        return all(s.is_terminal() for s in self.steps)

    def all_postconditions_satisfied(self) -> bool:
        return all(pc.satisfied for pc in self.postconditions)

    # snippet: plan_gate
    def is_ready_to_finalize(self) -> bool:
        """The gate. Every step terminal AND every postcondition satisfied."""
        return self.all_steps_terminal() and self.all_postconditions_satisfied()
    # endsnippet

    def to_render(self) -> str:
        """Markdown-ish render the model can read back."""
        marks = {
            StepStatus.pending.value: "[ ]",
            StepStatus.in_progress.value: "[.]",
            StepStatus.done.value: "[x]",
            StepStatus.blocked.value: "[!]",
        }
        lines: list[str] = [f"# Plan: {self.objective}", "", "## Steps"]
        for i, s in enumerate(self.steps, start=1):
            lines.append(f"{i}. {marks[s.status.value]} {s.description}")
            if s.evidence:
                lines.append(f"     evidence: {s.evidence}")
            if s.notes:
                lines.append(f"     notes: {s.notes}")
        lines.append("")
        lines.append("## Postconditions")
        for i, pc in enumerate(self.postconditions, start=1):
            mark = "[x]" if pc.satisfied else "[ ]"
            lines.append(f"{i}. {mark} {pc.description}")
            if pc.evidence:
                lines.append(f"     evidence: {pc.evidence}")
        return "\n".join(lines)

    # --- serialization (Ch 18 checkpointing) ----------------------------------

    def to_dict(self) -> dict:
        """Serialize to a JSON-friendly dict. Used by the Checkpointer."""
        return {
            "id": self.id,
            "objective": self.objective,
            "created_at": self.created_at.isoformat(),
            "steps": [s.to_dict() for s in self.steps],
            "postconditions": [pc.to_dict() for pc in self.postconditions],
        }

    @classmethod
    def from_dict(cls, d: dict) -> Plan:
        """Rebuild a Plan from its serialized form."""
        created_raw = d.get("created_at")
        if created_raw is None:
            created_at = datetime.now(timezone.utc)
        else:
            created_at = datetime.fromisoformat(created_raw)
        return cls(
            id=d.get("id") or str(uuid4()),
            objective=d["objective"],
            steps=[Step.from_dict(s) for s in d.get("steps", [])],
            postconditions=[
                Postcondition.from_dict(pc) for pc in d.get("postconditions", [])
            ],
            created_at=created_at,
        )


@dataclass
class PlanHolder:
    """Mutable slot for the current plan. Tools close over this holder so
    they can replace `holder.plan` without agent-code changes."""

    plan: Plan | None = None

    def require(self) -> Plan:
        if self.plan is None:
            raise RuntimeError("no active plan")
        return self.plan


# ---------------------------------------------------------------------------
# Tool factories
# ---------------------------------------------------------------------------
#
# The task spec renames `step_update` / `postcondition_verify` to
# `plan_mark_step_done` / `plan_mark_postcondition` for a consistent `plan_*`
# prefix. Behavior is unchanged from Chapter 16 — `plan_mark_step_done` still
# accepts any status string, not only "done", because a step can legitimately
# be marked blocked or in_progress.


def plan_create(holder: PlanHolder) -> Tool:
    """Tool factory for creating or replacing the session's plan."""

    @tool(side_effects={"write"})
    def plan_create(
        objective: str,
        steps: list[str],
        postconditions: list[str],
    ) -> str:
        """Create or replace the plan for this session.

        objective: one-sentence description of what you're trying to
                   accomplish.
        steps: ordered list of step descriptions. Each is a specific
               actionable item, not a vague intent.
        postconditions: list of conditions that must be true when you
                        declare the task complete. Examples: "file X
                        exists and contains Y"; "tests in module Z pass".

        Call this once at the start of any non-trivial task, before
        beginning work. If the plan is wrong mid-task, call this again
        to replace it — the harness records the rewrite.
        """
        holder.plan = Plan(
            objective=objective,
            steps=[
                Step(id=f"s{i}", description=d) for i, d in enumerate(steps)
            ],
            postconditions=[Postcondition(description=d) for d in postconditions],
        )
        return (
            f"plan created with {len(steps)} steps and "
            f"{len(postconditions)} postconditions"
        )

    return plan_create


def plan_mark_step_done(holder: PlanHolder) -> Tool:
    """Tool factory for updating a step's status (with mandatory evidence for done)."""

    @tool(side_effects={"write"})
    def plan_mark_step_done(
        step_number: int,
        status: str = "done",
        evidence: str = "",
        notes: str = "",
    ) -> str:
        """Update a step's status.

        step_number: 1-based index from `plan_show`.
        status: one of 'pending', 'in_progress', 'done', 'blocked'.
                Defaults to 'done' — the common case.
        evidence: required for 'done'. One-sentence proof of completion
                  (reference to a tool result, a scratchpad key, etc.).
        notes: optional free text.
        """
        plan = holder.require()
        if step_number < 1 or step_number > len(plan.steps):
            return (
                f"step_number {step_number} out of range "
                f"(1..{len(plan.steps)})"
            )
        try:
            new_status = StepStatus(status)
        except ValueError:
            return (
                f"invalid status {status!r}; "
                "use pending/in_progress/done/blocked"
            )
        if new_status == StepStatus.done and not evidence:
            return (
                "error: marking a step 'done' requires evidence. Describe "
                "what proved the step complete (e.g., 'wrote file and "
                "read it back; content matches')."
            )
        original = plan.steps[step_number - 1]
        plan.steps[step_number - 1] = Step(
            id=original.id,
            description=original.description,
            status=new_status,
            evidence=evidence or None,
            notes=notes,
        )
        return f"step {step_number} -> {status}"

    return plan_mark_step_done


def plan_mark_postcondition(holder: PlanHolder) -> Tool:
    """Tool factory for verifying a postcondition with evidence."""

    @tool(side_effects={"write"})
    def plan_mark_postcondition(
        postcondition_number: int,
        evidence: str,
    ) -> str:
        """Mark a postcondition as verified.

        postcondition_number: 1-based index.
        evidence: required. Concrete proof the postcondition holds.

        This is what the harness checks before letting you declare the
        task complete. Do not verify a postcondition without evidence.
        """
        plan = holder.require()
        if (
            postcondition_number < 1
            or postcondition_number > len(plan.postconditions)
        ):
            return (
                f"postcondition_number {postcondition_number} out of range "
                f"(1..{len(plan.postconditions)})"
            )
        if not evidence:
            return "error: evidence is required to verify a postcondition"
        original = plan.postconditions[postcondition_number - 1]
        plan.postconditions[postcondition_number - 1] = Postcondition(
            description=original.description,
            satisfied=True,
            evidence=evidence,
        )
        return f"postcondition {postcondition_number} verified"

    return plan_mark_postcondition


def plan_show(holder: PlanHolder) -> Tool:
    """Tool factory for the read-only plan view."""

    @tool(side_effects={"read"})
    def plan_show() -> str:
        """Display the current plan with step and postcondition status.

        Use this any time you want to re-orient — especially after long
        sub-tasks or compaction. The plan is durable; compaction won't
        lose it.
        """
        return holder.require().to_render()

    return plan_show


def plan_tools(holder: PlanHolder) -> list[Tool]:
    """Bundle of all four plan tools, ready to add to a ToolCatalog."""
    return [
        plan_create(holder),
        plan_mark_step_done(holder),
        plan_mark_postcondition(holder),
        plan_show(holder),
    ]
