"""The agent loop (Chapters 2 to 20).

`arun` calls the model, runs the tools it asks for, and repeats until the
model answers. Every subsystem in the book plugs in here as an optional
keyword argument, and leaving one out removes it completely.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from .agent_helpers import _one_turn
from .context.accountant import ContextAccountant, ContextSnapshot
from .cost.pricing import Usage, price_for
from .messages import Message, ToolCall, ToolResult, Transcript
from .providers.base import Provider, ProviderResponse, StreamEvent
from .tools.registry import ToolRegistry

if TYPE_CHECKING:
    from .checkpoint.store import Checkpointer
    from .context.compactor import Compactor
    from .cost.enforcer import BudgetEnforcer
    from .observability.tracing import SessionContext
    from .permissions.manager import PermissionManager
    from .plans.tools import PlanHolder
    from .tools.selector import ToolCatalog


MAX_ITERATIONS = 20

# Local token counts are estimates, and the tokenizers of current Claude
# models produce roughly 30% more tokens than older ones for the same text.
# Reservations use this margin so the estimate errs on the expensive side.
INPUT_ESTIMATE_MARGIN = 1.5


class IterationLimit(RuntimeError):
    """The agent used up its iterations without giving a final answer."""


@dataclass
class AgentRunResult:
    """Final outcome of one `arun` call.

    Check `stop_reason` before trusting `summary`: "end_turn" is a finished
    answer, "max_tokens" is a truncated one, "refusal" is neither.
    """

    summary: str
    tokens_used: int
    iterations_used: int
    transcript: Transcript
    stop_reason: str = "end_turn"
    cost_usd: float = 0.0


# snippet: arun
async def arun(
    provider: Provider,
    catalog: ToolCatalog | ToolRegistry,
    user_message: str,
    *,
    transcript: Transcript | None = None,
    system: str | None = None,
    max_iterations: int = MAX_ITERATIONS,
    on_event: Callable[[StreamEvent], None] | None = None,
    on_tool_call: Callable[[ToolCall], None] | None = None,
    on_tool_result: Callable[[ToolResult], None] | None = None,
    on_snapshot: Callable[[ContextSnapshot], None] | None = None,
    accountant: ContextAccountant | None = None,
    compactor: Compactor | None = None,
    pinned_tools: set[str] | None = None,
    tools_per_turn: int = 7,
    permission_manager: PermissionManager | None = None,
    plan_holder: PlanHolder | None = None,
    session_context: SessionContext | None = None,
    budget_enforcer: BudgetEnforcer | None = None,
    checkpointer: Checkpointer | None = None,
    session_id: str | None = None,
) -> AgentRunResult:
    if session_context is not None:
        from .observability.context import set_current

        set_current(session_context)

    fresh = transcript is None
    if transcript is None:
        transcript = Transcript(system=system)
    transcript.append(Message.user_text(user_message))
    tokens = 0
    cost = 0.0
    accountant = accountant or ContextAccountant()
    session_id = session_id or str(uuid4())
    if checkpointer is not None:
        await checkpointer.start_session(session_id, user_message, system)

    async def save() -> None:
        if checkpointer is not None:
            await checkpointer.save_checkpoint(
                session_id, transcript.to_dict(), _serialize_plan(plan_holder),
                budget_enforcer.spent_usd if budget_enforcer else cost,
            )

    if fresh:
        # A resumed run must not checkpoint here: that would hide the tool
        # calls that finished after the last checkpoint and before the crash.
        await save()

    with _span("agent.run", session_context):
        for iteration in range(1, max_iterations + 1):
            registry = _registry_for_turn(
                catalog, transcript, pinned_tools, tools_per_turn,
                permission_manager, checkpointer, session_id,
            )
            with _span("agent.turn", session_context, **{"harness.iteration": iteration}):
                # 1. Measure the context, and shrink it if it is nearly full.
                snapshot = accountant.snapshot(transcript, tools=registry.schemas())
                if on_snapshot is not None:
                    on_snapshot(snapshot)
                if snapshot.state == "red" and compactor is not None:
                    with _span("agent.compact", session_context):
                        compaction = await compactor.compact_if_needed(
                            transcript, registry.schemas()
                        )
                    if compaction.summarization_usage is not None:
                        usage = compaction.summarization_usage
                        tokens += usage.input_tokens + usage.output_tokens
                        cost += _bill(compactor.provider, usage, budget_enforcer)

                # 2. Call the model, inside a budget reservation.
                response = await _budgeted_turn(
                    provider, transcript, registry, accountant,
                    budget_enforcer, on_event, session_context,
                )
                tokens += response.input_tokens + response.output_tokens
                cost += _price(provider, response.usage)

                # 3. A refusal is not an answer, and its tool calls must not run.
                if response.stop_reason == "refusal":
                    await save()
                    return AgentRunResult(
                        response.text or "", tokens, iteration, transcript,
                        "refusal", cost,
                    )
                transcript.append(Message.from_assistant_response(response))

                # 4. No tool calls means the model is done, unless the plan says no.
                if response.is_final:
                    plan = getattr(plan_holder, "plan", None)
                    if plan is not None and not plan.is_ready_to_finalize():
                        transcript.append(Message.user_text(
                            "The plan is not complete. Review:\n\n" + plan.to_render()
                        ))
                        continue
                    await save()
                    if checkpointer is not None:
                        await checkpointer.set_session_status(session_id, "completed")
                    return AgentRunResult(
                        response.text or "", tokens, iteration, transcript,
                        response.stop_reason, cost,
                    )

                # 5. Run the tools and loop.
                await _run_tools(
                    registry, response, transcript, session_context,
                    on_tool_call, on_tool_result,
                )
                await save()

    raise IterationLimit(f"agent did not finish in {max_iterations} iterations")
# endsnippet


# snippet: budgeted_turn
async def _budgeted_turn(
    provider: Provider,
    transcript: Transcript,
    registry: ToolRegistry,
    accountant: ContextAccountant,
    budget: BudgetEnforcer | None,
    on_event: Callable[[StreamEvent], None] | None,
    ctx: SessionContext | None,
) -> ProviderResponse:
    """One model call that cannot start unless the budget covers its worst case."""
    model, name = _identify(provider)
    schemas = registry.schemas()
    estimate = 0
    reservation = 0.0
    if budget is not None:
        snapshot = accountant.snapshot(transcript, tools=schemas)
        estimate = int(snapshot.total_used * INPUT_ESTIMATE_MARGIN)
        max_output = getattr(provider, "max_output_tokens", 16_000)
        reservation = await budget.reserve(model, estimate, max_output, name)

    partial: list[str] = []
    with _span("gen_ai.completion", ctx, **{
        "gen_ai.provider.name": name, "gen_ai.request.model": model,
    }) as llm_span:
        try:
            response = await _one_turn(
                provider, transcript, schemas, on_event=on_event, partial_text=partial,
            )
        except asyncio.CancelledError:
            if partial:
                transcript.append(
                    Message.assistant_text("".join(partial) + " [interrupted]")
                )
            if budget is not None:
                # The provider bills an interrupted call. Record our estimate.
                output = accountant.count_tokens("".join(partial))
                budget.settle(reservation, model, Usage(estimate, output), name)
            raise
        except Exception:
            if budget is not None:
                budget.release(reservation)
            raise
        _set_attr(llm_span, "gen_ai.usage.input_tokens", response.input_tokens)
        _set_attr(llm_span, "gen_ai.usage.output_tokens", response.output_tokens)
        _set_attr(llm_span, "harness.cache_read_tokens", response.cache_read_tokens)
        _set_attr(llm_span, "harness.cost_usd", _price(provider, response.usage))
    if budget is not None:
        budget.settle(reservation, model, response.usage, name)
    return response
# endsnippet


# snippet: run_tools
async def _run_tools(
    registry: ToolRegistry,
    response: ProviderResponse,
    transcript: Transcript,
    ctx: SessionContext | None,
    on_tool_call: Callable[[ToolCall], None] | None,
    on_tool_result: Callable[[ToolResult], None] | None,
) -> None:
    """Run each call in order. Every call gets a result, whatever happens."""
    pending = [ToolCall(id=r.id, name=r.name, args=dict(r.args))
               for r in response.tool_calls]
    runnable = response.stop_reason in ("tool_use", "end_turn")
    try:
        while pending:
            call = pending[0]
            if on_tool_call is not None:
                on_tool_call(call)
            if runnable:
                with _span("tool.call", ctx, **{"tool.name": call.name}) as tool_span:
                    result = await registry.adispatch(call.name, call.args, call.id)
                    _set_attr(tool_span, "tool.is_error", result.is_error)
            else:
                # Cut off mid-reply: the arguments may be half a JSON object.
                result = ToolResult(
                    call.id,
                    f"not executed: the reply stopped early ({response.stop_reason})",
                    is_error=True,
                )
            transcript.append(Message.tool_result(result))
            pending.pop(0)
            if on_tool_result is not None:
                on_tool_result(result)
    except asyncio.CancelledError:
        # A tool call without a result makes the next request invalid.
        for call in pending:
            transcript.append(Message.tool_result(ToolResult(
                call.id, "interrupted: the outcome is unknown", is_error=True,
            )))
        raise
# endsnippet


# snippet: registry_for_turn
def _registry_for_turn(
    catalog: ToolCatalog | ToolRegistry,
    transcript: Transcript,
    pinned_tools: set[str] | None,
    tools_per_turn: int,
    permission_manager: PermissionManager | None,
    checkpointer: Checkpointer | None,
    session_id: str | None,
) -> ToolRegistry:
    """Build this turn's registry with every guard attached.

    A catalog produces a new registry each turn, so the guards have to be
    passed in each turn. Forgetting one here disables it silently.
    """
    if isinstance(catalog, ToolRegistry):
        return catalog.with_guards(permission_manager, checkpointer, session_id)
    from .tools.selector import query_from_transcript

    return ToolRegistry(
        tools=catalog.select(
            query_from_transcript(transcript), k=tools_per_turn,
            must_include=pinned_tools,
        ),
        permission_manager=permission_manager,
        checkpointer=checkpointer,
        session_id=session_id,
        loop_guard=catalog,
    )
# endsnippet


def _identify(provider: Provider) -> tuple[str, str]:
    """(model, provider name). Prices belong to models, not to vendors."""
    return getattr(provider, "model", "") or provider.name, provider.name


def _price(provider: Provider, usage: Usage) -> float:
    return price_for(*_identify(provider)).cost(usage)


def _bill(provider: Provider, usage: Usage, budget: BudgetEnforcer | None) -> float:
    if budget is not None:
        model, name = _identify(provider)
        return budget.record(model, usage, name)
    return _price(provider, usage)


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
