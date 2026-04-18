"""The canonical agent loop (Appendix F.3).

`arun` is the final signature referenced by Chapter 22's multi-provider
example and shipped by the companion repo. Every parameter past
`user_message` is keyword-only so that new parameters added by future
chapters never collide with positional arguments.

This implementation uses `TYPE_CHECKING` guards for modules that live in
other batches (compactor, selector/catalog, plan holder, observability
spans, budget enforcer, checkpointer). If those modules aren't installed
the loop still runs — missing-feature paths fall back to no-ops.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable
from uuid import uuid4

from .agent_helpers import _one_turn
from .messages import Message, ToolCall, ToolResult, Transcript
from .providers.base import Provider, StreamEvent
from .tools.base import Tool
from .tools.registry import ToolRegistry
from .context.accountant import ContextAccountant, ContextSnapshot


if TYPE_CHECKING:  # pragma: no cover - types only; modules ship in other batches.
    from .checkpoint.store import Checkpointer                  # Ch 21
    from .context.compactor import Compactor                    # Ch 8
    from .cost.enforcer import BudgetEnforcer                   # Ch 20
    from .observability.tracing import SessionContext           # Ch 18
    from .plans.tools import PlanHolder                         # Ch 16
    from .tools.selector import ToolCatalog                     # Ch 12


MAX_ITERATIONS = 20  # Ch 2; superseded by BudgetEnforcer in Ch 20


@dataclass
class AgentRunResult:
    """Final outcome of one `arun` invocation."""

    summary: str
    tokens_used: int
    iterations_used: int
    transcript: Transcript


async def arun(
    provider: Provider,                                          # Ch 3
    catalog: "ToolCatalog | ToolRegistry",                       # Ch 12 (was: registry)
    user_message: str,                                           # Ch 2
    *,
    transcript: Transcript | None = None,                        # Ch 5 (chat continuity)
    system: str | None = None,                                   # Ch 3
    on_event: Callable[[StreamEvent], None] | None = None,       # Ch 5
    on_tool_call: Callable[[ToolCall], None] | None = None,      # Ch 5 (visible tool use)
    on_tool_result: Callable[[ToolResult], None] | None = None,  # Ch 5 (visible tool use)
    on_snapshot: Callable[[ContextSnapshot], None] | None = None,  # Ch 7
    accountant: ContextAccountant | None = None,                 # Ch 7
    compactor: "Compactor | None" = None,                        # Ch 8
    pinned_tools: set[str] | None = None,                        # Ch 12
    tools_per_turn: int = 7,                                     # Ch 12
    plan_holder: "PlanHolder | None" = None,                     # Ch 16
    session_context: "SessionContext | None" = None,             # Ch 18
    budget_enforcer: "BudgetEnforcer | None" = None,             # Ch 20
    checkpointer: "Checkpointer | None" = None,                  # Ch 21
    session_id: str | None = None,                               # Ch 21
) -> AgentRunResult:
    """Run the agent loop until a final answer or termination.

    Returns an `AgentRunResult` with the final summary text, token and
    iteration counts, and the full transcript for downstream consumers
    (sub-agent spawner, eval runner, checkpointer).
    """
    # ------------------------------------------------------------------
    # Observability + budget setup.
    # ------------------------------------------------------------------
    ctx = session_context
    if ctx is not None:
        try:
            from .observability.context import set_current

            set_current(ctx)
        except Exception:  # pragma: no cover - observability module may be absent
            pass

    if budget_enforcer is not None:
        try:
            budget_enforcer.attach_task(asyncio.current_task())
        except Exception:  # pragma: no cover - enforcer may not be installed
            pass

    # ------------------------------------------------------------------
    # Initial transcript + session bootstrap.
    # ------------------------------------------------------------------
    # Task-mode: caller passed no transcript → we build a fresh one that
    # dies with this arun call. Chat-mode: caller passed an existing
    # transcript → we append to it so prior turns stay visible.
    if transcript is None:
        transcript = Transcript(system=system)
    transcript.append(Message.user_text(user_message))
    accountant = accountant or ContextAccountant()
    session_id = session_id or str(uuid4())

    if checkpointer is not None:
        await checkpointer.start_session(session_id, user_message, system)

    total_tokens = 0
    iterations = 0

    # ------------------------------------------------------------------
    # Main loop.
    # ------------------------------------------------------------------
    with _span("agent.run", ctx) as _run_span:
        for iteration in range(MAX_ITERATIONS):
            iterations = iteration + 1
            registry = _registry_for_turn(
                catalog, transcript, pinned_tools, tools_per_turn,
                checkpointer=checkpointer, session_id=session_id,
            )

            with _span("agent.turn", ctx, **{"harness.iteration": iteration}):
                snapshot = accountant.snapshot(transcript, tools=registry.schemas())
                if on_snapshot is not None:
                    on_snapshot(snapshot)

                if snapshot.state == "red" and compactor is not None:
                    with _span("agent.compact", ctx):
                        await compactor.compact_if_needed(
                            transcript, registry.schemas()
                        )

                partial_text: list[str] = []
                with _span(
                    "gen_ai.completion", ctx,
                    **{"gen_ai.system": provider.name},
                ) as llm_span:
                    try:
                        response = await _one_turn(
                            provider, transcript, registry.schemas(),
                            on_event=on_event, partial_text=partial_text,
                        )
                    except asyncio.CancelledError:
                        if partial_text:
                            transcript.append(Message.assistant_text(
                                "".join(partial_text) + " [interrupted]"
                            ))
                        raise
                    _set_attr(llm_span, "gen_ai.usage.input_tokens",
                              response.input_tokens)
                    _set_attr(llm_span, "gen_ai.usage.output_tokens",
                              response.output_tokens)

                total_tokens += response.input_tokens + response.output_tokens
                if budget_enforcer is not None:
                    budget_enforcer.record(
                        response.input_tokens,
                        response.output_tokens,
                        provider.name,
                    )

                # ------------------------------------------------------
                # Final answer? Commit it and (maybe) return.
                # ------------------------------------------------------
                if response.is_final:
                    final_text = response.text or ""
                    if plan_holder is not None and getattr(plan_holder, "plan", None) is not None:
                        plan = plan_holder.plan
                        if not plan.is_ready_to_finalize():
                            transcript.append(Message.from_assistant_response(response))
                            transcript.append(Message.user_text(
                                "The plan is not complete. Review:\n\n"
                                + plan.to_render()
                            ))
                            continue
                    transcript.append(Message.from_assistant_response(response))
                    result = AgentRunResult(
                        summary=final_text,
                        tokens_used=total_tokens,
                        iterations_used=iterations,
                        transcript=transcript,
                    )
                    if checkpointer is not None:
                        await checkpointer.save_checkpoint(
                            session_id,
                            _serialize_transcript(transcript),
                            _serialize_plan(plan_holder),
                            _spent_usd(budget_enforcer),
                        )
                    return result

                # ------------------------------------------------------
                # Tool calls — commit the assistant message once (carrying
                # all N tool_call blocks), then dispatch each in arrival
                # order. One tool_result message per call, matching our
                # in-transcript convention from Chapter 3.
                # ------------------------------------------------------
                transcript.append(Message.from_assistant_response(response))

                for ref in response.tool_calls:
                    call = ToolCall(
                        id=ref.id,
                        name=ref.name,
                        args=dict(ref.args),
                    )
                    if on_tool_call is not None:
                        on_tool_call(call)
                    with _span(
                        "tool.call", ctx, **{"tool.name": call.name}
                    ) as tool_span:
                        tool_result = await registry.adispatch(
                            call.name, call.args, call.id
                        )
                        _set_attr(tool_span, "tool.is_error", tool_result.is_error)
                    transcript.append(Message.tool_result(tool_result))
                    if on_tool_result is not None:
                        on_tool_result(tool_result)

                if checkpointer is not None:
                    await checkpointer.save_checkpoint(
                        session_id,
                        _serialize_transcript(transcript),
                        _serialize_plan(plan_holder),
                        _spent_usd(budget_enforcer),
                    )

    raise RuntimeError(
        f"agent did not finish in {MAX_ITERATIONS} iterations"
    )


# ----------------------------------------------------------------------
# Helpers kept local so the module runs without the other batches.
# ----------------------------------------------------------------------


def _registry_for_turn(
    catalog: "ToolCatalog | ToolRegistry",
    transcript: Transcript,
    pinned_tools: set[str] | None,
    tools_per_turn: int,
    *,
    checkpointer: "Checkpointer | None" = None,
    session_id: str | None = None,
) -> ToolRegistry:
    """Build the per-turn registry.

    If `catalog` is a full `ToolCatalog` (Ch 12), use dynamic selection.
    Otherwise assume it's already a `ToolRegistry` and pass it through.
    """
    if isinstance(catalog, ToolRegistry):
        return catalog
    if hasattr(catalog, "select"):
        try:
            from .tools.selector import query_from_transcript  # Ch 12

            query = query_from_transcript(transcript)
        except Exception:  # pragma: no cover - selector may not be installed
            query = ""
        selected: list[Tool] = catalog.select(
            query, k=tools_per_turn, must_include=pinned_tools
        )
        return ToolRegistry(
            tools=selected,
            checkpointer=checkpointer,
            session_id=session_id,
        )
    raise TypeError(
        f"expected ToolCatalog or ToolRegistry, got {type(catalog).__name__}"
    )


class _NullSpan:
    """No-op span returned when observability module isn't installed."""

    def __enter__(self) -> "_NullSpan":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None

    def set_attribute(self, key: str, value: Any) -> None:  # pragma: no cover
        return None


def _span(name: str, ctx: "SessionContext | None", **attributes: Any) -> Any:
    """Open a tracing span if observability is installed; else no-op."""
    if ctx is None:
        return _NullSpan()
    try:
        from .observability.tracing import span

        return span(name, ctx, **attributes)
    except Exception:  # pragma: no cover - observability may not be installed
        return _NullSpan()


def _set_attr(span_obj: Any, key: str, value: Any) -> None:
    setter = getattr(span_obj, "set_attribute", None)
    if setter is not None:
        try:
            setter(key, value)
        except Exception:  # pragma: no cover
            pass


def _serialize_transcript(transcript: Transcript) -> dict:
    return transcript.to_dict()


def _serialize_plan(plan_holder: "PlanHolder | None") -> dict | None:
    if plan_holder is None:
        return None
    plan = getattr(plan_holder, "plan", None)
    if plan is None:
        return None
    to_dict = getattr(plan, "to_dict", None)
    if callable(to_dict):
        return to_dict()
    return None


def _spent_usd(enforcer: "BudgetEnforcer | None") -> float:
    if enforcer is None:
        return 0.0
    return float(getattr(enforcer, "spent_usd", 0.0))
