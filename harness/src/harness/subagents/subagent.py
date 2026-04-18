"""SubagentSpec, SubagentResult, and SubagentBudgetExceeded — Chapter 15.

The sub-agent primitive. A sub-agent is itself an agent running the same loop,
but with a restricted tool catalog, a bounded context budget, and a structured
return shape that only exposes a compact summary to the parent. The parent
never sees the sub-agent's full transcript — this is what keeps multi-agent
context from exploding.
"""
from __future__ import annotations

from dataclasses import dataclass


class SubagentBudgetExceeded(Exception):
    """Raised when the per-session spawn budget for sub-agents is exhausted.

    Propagates through the spawner and the spawn tool so the caller can see
    explicitly that the limit was hit rather than getting a silent zero-count
    `SubagentResult`.
    """


@dataclass(frozen=True)
class SubagentSpec:
    """What a sub-agent is told to do.

    Frozen so the spec is hashable and safe to share across tasks. The parent
    writes the spec; the spawner and the sub-agent only read it.
    """

    objective: str
    """The specific task the sub-agent should accomplish. Operationally
    specific ("read files X and Y, report their schemas"), not vague."""

    output_format: str
    """The exact format the sub-agent should return its answer in."""

    tools_allowed: list[str]
    """Tool names the sub-agent is permitted to use. The spawner filters the
    catalog down to only these tools before running the sub-agent."""

    max_iterations: int = 20
    """Hard cap on turns for this sub-agent."""

    max_tokens: int = 50_000
    """Context-window budget for the sub-agent (passed to ContextAccountant)."""

    system_override: str | None = None
    """Optional system prompt. If None, a default sub-agent system prompt is
    synthesized from the spec."""


@dataclass
class SubagentResult:
    """What a sub-agent returns to its parent.

    Mutable (not frozen) so callers can inspect fields without copy-on-write
    friction. `summary` is what lands in the parent's context; `tokens_used`
    and `iterations_used` come from the sub-run's `AgentRunResult` and allow
    the parent (or budget enforcer) to account for sub-agent cost.
    """

    summary: str
    tokens_used: int
    iterations_used: int
    error: str | None = None
