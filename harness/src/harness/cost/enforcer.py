"""BudgetEnforcer — per-session hard USD cap with auto-termination (Ch 20).

The cap is enforced in `record()`: after every turn, the harness calls
`record(input_tokens, output_tokens, model)`. When cumulative cost crosses
`max_usd`, `_halt()` runs — it raises `BudgetExceeded` immediately (so the
caller sees the failure synchronously) and ALSO cancels the tracked task
as belt-and-suspenders. The cancellation is redundant when the record call
itself is on the task's stack (the raise unwinds the loop), but it matters
if `record` ever gets invoked from a separate watchdog coroutine.

Pricing is a class parameter, not hardcoded — but `DEFAULT_PRICING` supplies
a reasonable default so `BudgetEnforcer(max_usd=5)` just works. Prices move;
the harness should not rely on them living in source.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field


class BudgetExceeded(Exception):
    """Raised when cumulative session cost reaches `BudgetEnforcer.max_usd`.

    The loop sees this propagate out of `record()`; the same `CancelledError`
    path Chapter 5 built for user Ctrl-C is used by the enforcer for
    budget-triggered termination.
    """


# Pricing as of spring 2026. USD per 1M tokens, (input_rate, output_rate).
# This lives as a module-level constant so tests can reference it, but
# production deployments should pass their own `pricing` to the enforcer.
DEFAULT_PRICING: dict[str, tuple[float, float]] = {
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-opus-4-6": (5.0, 25.0),
    "claude-haiku": (0.8, 4.0),
    "claude-haiku-4-6": (0.8, 4.0),
    "gpt-5": (1.25, 10.0),
    "gpt-5.2": (1.75, 14.0),
    "anthropic": (3.0, 15.0),
    "openai": (1.25, 10.0),
    # Local/free providers — zero-rate so LocalProvider demos in the
    # Ch 7–17 examples don't log fictitious Opus-tier cost via the
    # _UNKNOWN_PRICE fallback.
    "local": (0.0, 0.0),
    "stub": (0.0, 0.0),
}

# Pricing fallback when a model isn't in the table. Deliberately expensive so
# unknown-model usage is visible in the cost numbers rather than silently
# under-counted.
_UNKNOWN_PRICE: tuple[float, float] = (5.0, 25.0)


@dataclass
class BudgetEnforcer:
    """Hard per-session cost cap.

    `pricing` is a map of `model_name -> (input_usd_per_million, output_usd_per_million)`.
    Callers that want different prices pass a different map; the default is
    `DEFAULT_PRICING`.
    """

    max_usd: float
    alert_thresholds: list[float] = field(default_factory=lambda: [0.5, 0.8])
    pricing: dict[str, tuple[float, float]] = field(
        default_factory=lambda: dict(DEFAULT_PRICING)
    )
    spent_usd: float = field(default=0.0, init=False)
    alerted: set[float] = field(default_factory=set, init=False)
    _cancelled_task: asyncio.Task | None = field(default=None, init=False)

    def attach_task(self, task: asyncio.Task | None) -> None:
        """Register the task that should be cancelled on budget exceed.

        Called once by `arun` at entry. Safe to call with `None` — in that
        case only the `raise` path applies (no task cancellation).
        """
        self._cancelled_task = task

    def record(
        self,
        input_tokens: int,
        output_tokens: int,
        model: str,
    ) -> None:
        """Account for a completed turn. May raise `BudgetExceeded`."""
        cost = self._price(model, input_tokens, output_tokens)
        self.spent_usd += cost

        for threshold in sorted(self.alert_thresholds):
            if threshold in self.alerted:
                continue
            if self.max_usd > 0 and self.spent_usd / self.max_usd >= threshold:
                self.alerted.add(threshold)
                print(
                    f"[BUDGET WARNING] ${self.spent_usd:.2f} / "
                    f"${self.max_usd:.2f} ({threshold * 100:.0f}% reached)"
                )

        if self.spent_usd >= self.max_usd:
            self._halt()

    def _halt(self) -> None:
        """Terminate the session. Always raises `BudgetExceeded`.

        Also cancels the attached task as belt-and-suspenders: if `record`
        ever runs on a coroutine other than the loop, the cancellation wakes
        the loop up. When `record` runs inline (the common case), the raise
        unwinds the stack and the `cancel()` is redundant but harmless.
        """
        if self._cancelled_task is not None and not self._cancelled_task.done():
            print(
                f"[BUDGET HALT] ${self.spent_usd:.2f} exceeds "
                f"${self.max_usd:.2f}; cancelling session"
            )
            self._cancelled_task.cancel()
        raise BudgetExceeded(
            f"session budget ${self.max_usd:.2f} exceeded: "
            f"${self.spent_usd:.2f}"
        )

    def _price(self, model: str, in_toks: int, out_toks: int) -> float:
        in_rate, out_rate = self.pricing.get(model, _UNKNOWN_PRICE)
        return (in_toks * in_rate + out_toks * out_rate) / 1_000_000
