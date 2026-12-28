"""Measure what each harness component still contributes (Chapter 22)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from .runner import EvalResult, cost_per_success


@dataclass(frozen=True)
class AblationRow:
    removed: str
    pass_rate: float
    cost_per_success: float


# snippet: ablate
async def ablate(
    components: frozenset[str],
    run_suite: Callable[[frozenset[str]], Awaitable[list[EvalResult]]],
) -> list[AblationRow]:
    """Run the suite with everything, then once without each component."""
    rows: list[AblationRow] = []
    for removed in ["(nothing)", *sorted(components)]:
        results = await run_suite(components - {removed})
        if not results:
            raise ValueError("run_suite returned no results")
        rows.append(AblationRow(
            removed,
            sum(r.passed for r in results) / len(results),
            cost_per_success(results),
        ))
    return rows
# endsnippet
