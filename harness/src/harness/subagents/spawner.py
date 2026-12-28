"""SubagentSpawner — budget-aware, one-level sub-agent delegation (Chapter 15).

One level deep by construction: `spawn_subagent` is the only way to create a
sub-agent, and it is exposed as a tool to the parent but not included in the
sub-agent's catalog. The spawner also enforces a per-session spawn budget via
an internal counter, producing a `SubagentBudgetExceeded` that propagates to
the caller (not swallowed into a zero-count result).

The result type is `SubagentResult` but the real `arun` returns `AgentRunResult`
(Appendix F.3). `tokens_used` and `iterations_used` flow through from that
result so cost attribution is faithful.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..agent import AgentRunResult, arun
from ..context.accountant import ContextAccountant, ContextBudget
from ..cost.enforcer import BudgetEnforcer, BudgetExceeded
from ..observability.context import get_current_session_context
from ..observability.tracing import SessionContext, span
from ..permissions.manager import PermissionManager
from ..providers.base import Provider
from ..tools.selector import ToolCatalog
from .subagent import SubagentBudgetExceeded, SubagentResult, SubagentSpec


@dataclass
class SubagentSpawner:
    """Spawn sub-agents with a session-bounded spawn count.

    The spawner is *not* itself exposed to a sub-agent — sub-agents cannot
    spawn sub-agents, matching Claude Code's one-level-deep design.
    """

    provider: Provider
    catalog: ToolCatalog
    max_subagents_per_session: int = 5
    # Shared with the parent on purpose. A sub-agent that skips the gate or
    # the budget is a way around both.
    permission_manager: PermissionManager | None = None
    budget_enforcer: BudgetEnforcer | None = None
    _spawn_count: int = field(default=0, init=False)

    @property
    def spawn_count(self) -> int:
        """Number of sub-agents spawned so far this session (for tests/telemetry)."""
        return self._spawn_count

    async def spawn(
        self,
        spec: SubagentSpec,
        parent_scratchpad_root: str | None = None,
        justification: str = "",
    ) -> SubagentResult:
        """Run a sub-agent synchronously (from the caller's perspective).

        Awaits `arun` on the sub-agent; the sub-agent sees a fresh transcript,
        a restricted catalog, and a dedicated context budget.
        """
        if self._spawn_count >= self.max_subagents_per_session:
            raise SubagentBudgetExceeded(
                f"spawn budget of {self.max_subagents_per_session} exhausted"
            )
        self._spawn_count += 1
        number = self._spawn_count  # parallel spawns change the counter

        # Restrict the catalog to the tools the sub-agent is allowed.
        allowed_names = set(spec.tools_allowed)
        allowed_tools = [t for t in self.catalog.tools if t.name in allowed_names]
        sub_catalog = ToolCatalog(tools=allowed_tools)

        # Fresh accountant with a spec-bounded window.
        accountant = ContextAccountant(
            budget=ContextBudget(window_size=spec.max_tokens)
        )

        # Inherit the parent's observability session; override agent_id so the
        # sub-agent's spans group separately under the shared session_id.
        try:
            parent_ctx = get_current_session_context()
        except RuntimeError:
            parent_ctx = SessionContext()
        sub_ctx = parent_ctx.subagent(agent_id=f"sub-{number}")

        system = spec.system_override or _default_subagent_system(spec)

        user_message = (
            f"Objective: {spec.objective}\n\n"
            f"Return format: {spec.output_format}"
        )

        with span(
            "subagent.spawn",
            sub_ctx,
            **{
                "subagent.objective_preview": spec.objective[:200],
                "subagent.tools_allowed": ",".join(spec.tools_allowed),
                "subagent.justification": justification[:200],
            },
        ):
            try:
                result: AgentRunResult = await arun(
                    provider=self.provider,
                    catalog=sub_catalog,
                    user_message=user_message,
                    system=system,
                    accountant=accountant,
                    session_context=sub_ctx,
                    max_iterations=spec.max_iterations,
                    tools_per_turn=max(1, len(allowed_tools)),
                    permission_manager=self.permission_manager,
                    budget_enforcer=self.budget_enforcer,
                )
            except (SubagentBudgetExceeded, BudgetExceeded):
                # Budget failures propagate — they are not a sub-agent result.
                raise
            except Exception as e:  # noqa: BLE001 — surface any failure as error
                return SubagentResult(
                    summary="",
                    tokens_used=0,
                    iterations_used=0,
                    error=f"{type(e).__name__}: {e}",
                )

        return SubagentResult(
            summary=result.summary,
            tokens_used=result.tokens_used,
            iterations_used=result.iterations_used,
        )


def _default_subagent_system(spec: SubagentSpec) -> str:
    """Build the standard sub-agent system prompt from the spec.

    When ``spec.tools_allowed`` is non-empty, the prompt includes an explicit
    "must call at least one tool" clause. Smaller / weaker models (e.g. 7B-class
    local models via Ollama) sometimes narrate bash commands in text instead of
    dispatching them — ``iterations_used=1`` with a plausible-sounding summary
    and zero tool calls. The explicit clause guards against that failure mode.
    """
    header = (
        "You are a sub-agent. You have one objective:\n\n"
        f"{spec.objective}\n\n"
        "Return your answer in this format:\n"
        f"{spec.output_format}\n\n"
        f"You have the following tools available: {spec.tools_allowed}.\n"
        f"You have a maximum of {spec.max_iterations} iterations.\n"
        f"You have a maximum of {spec.max_tokens} tokens of context.\n"
    )
    mandate = ""
    if spec.tools_allowed:
        mandate = (
            "\nYou MUST call at least one tool from your allowed list before\n"
            "producing your final answer. Do not describe what you would do — do it.\n"
            "Describing a tool call in prose without actually invoking it is a failure.\n"
        )
    footer = (
        "\nWhen you have completed the objective, produce your final answer in the\n"
        "requested format. Do not continue working after you have the answer.\n"
        "If you cannot complete the objective (missing data, scope unclear), say\n"
        "so explicitly — do not fabricate."
    )
    return header + mandate + footer
