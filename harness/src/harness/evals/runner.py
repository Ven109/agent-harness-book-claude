"""Eval harness — Chapter 19.

`EvalCase`, `EvalResult`, `EvalRunner`, and `_RecordingCatalog`. The recording
catalog is the editorial-audit fix: the Chapter 19 sketch handwaved
tool-call observation, but `required_tools` and `forbidden_tools` must
actually work for the eval runner to be useful. `_RecordingCatalog` wraps a
`ToolCatalog`, returns wrapped `Tool` instances whose `arun`/`run` record the
dispatched name before delegating — so `EvalRunner.run_one` has a faithful
list of what the model actually called.

The runner consumes `arun`'s `AgentRunResult` (Appendix F.3). No `.summary`
string hacks — the fields are read directly.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, cast

from ..agent import AgentRunResult, arun
from ..cost.enforcer import BudgetEnforcer
from ..providers.base import Provider
from ..tools.base import Tool
from ..tools.selector import ToolCatalog


# ---------------------------------------------------------------------------
# Case / Result data classes
# ---------------------------------------------------------------------------


@dataclass
class EvalCase:
    """A single golden trajectory test.

    Optional checks layer on top of the base run:
      - `check_answer`: deterministic correctness check over the final text.
      - `required_tools`: tools the agent must have dispatched at least once.
      - `forbidden_tools`: tools the agent must NOT have dispatched.
      - `max_tokens` / `max_iterations`: cost / length ceilings.
    """

    id: str
    description: str
    user_message: str
    system: str | None = None

    required_tools: list[str] = field(default_factory=list)
    forbidden_tools: list[str] = field(default_factory=list)
    check_answer: Callable[[str], bool] | None = None
    max_tokens: int | None = None
    max_iterations: int | None = None


@dataclass
class EvalResult:
    """Outcome of running a single `EvalCase`."""

    case_id: str
    passed: bool
    failures: list[str]
    final_answer: str
    tokens_used: int
    iterations_used: int
    duration_seconds: float
    cost_usd: float = 0.0


# ---------------------------------------------------------------------------
# Recording catalog — observes tool dispatches
# ---------------------------------------------------------------------------


class _RecordingCatalog:
    """Wraps a `ToolCatalog`, records dispatched tool names.

    The catalog's public interface (Ch 12) is `select(query, k, must_include)`
    plus the underlying `.tools` attribute. We delegate everything else to
    the inner catalog and intercept `select` to wrap every returned `Tool`.
    Each wrapped tool appends its name to `observed` the moment its
    `arun`/`run` is invoked by `ToolRegistry.adispatch`.
    """

    def __init__(self, inner: ToolCatalog, observed: list[str]) -> None:
        self._inner = inner
        self._observed = observed

    # Expose the underlying tools list so things like `SubagentSpawner`
    # that filter by name still work when handed a recording catalog.
    @property
    def tools(self) -> list[Tool]:
        return [self._wrap(t) for t in self._inner.tools]

    def select(
        self,
        query: str,
        k: int = 7,
        must_include: set[str] | None = None,
    ) -> list[Tool]:
        tools = self._inner.select(query, k=k, must_include=must_include)
        return [self._wrap(t) for t in tools]

    def __getattr__(self, name: str) -> Any:
        """Fallthrough for any other catalog method we haven't specifically
        wrapped — keeps the proxy transparent to future catalog extensions."""
        return getattr(self._inner, name)

    def _wrap(self, source: Tool) -> Tool:
        observed = self._observed
        tool_name = source.name

        if source.arun is not None:
            original_arun = source.arun

            async def recording_arun(**kwargs: Any) -> str:
                observed.append(tool_name)
                return await original_arun(**kwargs)

            return Tool(
                name=source.name,
                description=source.description,
                input_schema=source.input_schema,
                arun=recording_arun,
                side_effects=source.side_effects,
            )

        assert source.run is not None  # one of run/arun is set, per Ch 4

        original_run = source.run

        def recording_run(**kwargs: Any) -> str:
            observed.append(tool_name)
            return original_run(**kwargs)

        return Tool(
            name=source.name,
            description=source.description,
            input_schema=source.input_schema,
            run=recording_run,
            side_effects=source.side_effects,
        )


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


@dataclass
class EvalRunner:
    """Executes eval cases against a provider + catalog.

    Sequential by default. For larger suites, parallelize by gathering
    independent `run_one` tasks with a semaphore to rate-limit the provider.
    """

    provider: Provider
    catalog: ToolCatalog
    # Extra keyword arguments for `arun`, called once per case so that
    # budgets and compactors are never shared between cases.
    run_kwargs: Callable[[], dict[str, Any]] = dict

    async def run_one(self, case: EvalCase) -> EvalResult:
        start = time.time()
        tool_calls_observed: list[str] = []
        recording_catalog = _RecordingCatalog(self.catalog, tool_calls_observed)

        kwargs = self.run_kwargs()
        budget = kwargs.setdefault("budget_enforcer", BudgetEnforcer(max_usd=float("inf")))
        try:
            result: AgentRunResult = await arun(
                provider=self.provider,
                catalog=cast(ToolCatalog, recording_catalog),
                user_message=case.user_message,
                system=case.system,
                **kwargs,
            )
        except Exception as exc:  # noqa: BLE001 — evals swallow to keep running
            return EvalResult(
                case_id=case.id,
                passed=False,
                failures=[f"crashed: {type(exc).__name__}: {exc}"],
                final_answer="",
                tokens_used=0,
                iterations_used=0,
                duration_seconds=time.time() - start,
                cost_usd=budget.spent_usd,
            )

        failures: list[str] = []
        if result.stop_reason != "end_turn":
            failures.append(f"stopped early: {result.stop_reason}")

        if case.check_answer is not None and not case.check_answer(result.summary):
            failures.append("answer check failed")

        for required in case.required_tools:
            if required not in tool_calls_observed:
                failures.append(f"required tool not called: {required}")

        for forbidden in case.forbidden_tools:
            if forbidden in tool_calls_observed:
                failures.append(f"forbidden tool called: {forbidden}")

        if case.max_tokens is not None and result.tokens_used > case.max_tokens:
            failures.append(
                f"tokens_used {result.tokens_used} > {case.max_tokens}"
            )

        if (
            case.max_iterations is not None
            and result.iterations_used > case.max_iterations
        ):
            failures.append(
                f"iterations_used {result.iterations_used} > {case.max_iterations}"
            )

        return EvalResult(
            case_id=case.id,
            passed=len(failures) == 0,
            failures=failures,
            final_answer=result.summary,
            tokens_used=result.tokens_used,
            iterations_used=result.iterations_used,
            duration_seconds=time.time() - start,
            cost_usd=budget.spent_usd,
        )

    async def run_all(self, cases: list[EvalCase]) -> list[EvalResult]:
        """Run a suite of cases sequentially. Prints one line per case."""
        results: list[EvalResult] = []
        for case in cases:
            result = await self.run_one(case)
            marker = "PASS" if result.passed else "FAIL"
            failure_suffix = (
                f" -- {', '.join(result.failures)}" if result.failures else ""
            )
            print(
                f"[{marker}] {case.id}: {case.description} "
                f"[{result.tokens_used} tok, {result.duration_seconds:.1f}s]"
                f"{failure_suffix}"
            )
            results.append(result)
        return results


# snippet: cost_per_success
def cost_per_success(results: list[EvalResult]) -> float:
    """Total spend divided by successes. Failed runs cost money too."""
    successes = sum(r.passed for r in results)
    total = sum(r.cost_usd for r in results)
    return total / successes if successes else float("inf")
# endsnippet
