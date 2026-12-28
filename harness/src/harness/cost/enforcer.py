"""BudgetEnforcer: hard USD caps, reserved before the call (Ch 8, Ch 20).

Counting after the call lets one expensive turn overshoot the cap, and lets
ten parallel sub-agents each pass the same check at the same moment. So a
call first *reserves* its worst case. If any cap in the chain cannot cover
it, the call never happens. Afterwards `settle` swaps the reservation for
the real cost.

Budgets form a chain through `parent`: task -> user -> tenant -> day. A
reservation must fit in every link.

State is in-process. With more than one worker, keep `spent` and `reserved`
in a shared store and make reserve() one atomic operation there.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from .pricing import Price, Usage, price_for


class BudgetExceeded(Exception):
    """The next call does not fit in the remaining budget."""

    def __init__(self, scope: str, limit: float, spent: float, needed: float) -> None:
        self.scope = scope
        super().__init__(
            f"{scope} budget ${limit:.2f}: ${spent:.4f} spent or reserved, "
            f"next call needs up to ${needed:.4f}"
        )


@dataclass(frozen=True)
class UsageRecord:
    """One billed call, ready for a ledger table or a metrics pipeline."""

    model: str
    usage: Usage
    cost_usd: float
    labels: dict[str, str]


@dataclass
class BudgetEnforcer:
    max_usd: float
    scope: str = "task"
    parent: BudgetEnforcer | None = None
    # Reset the counters every N seconds, for "per day" caps. None = never.
    window_seconds: float | None = None
    thresholds: tuple[float, ...] = (0.5, 0.8)
    # Called once per threshold. Use it to warn, or to lower the effort.
    on_threshold: Callable[[float, BudgetEnforcer], None] | None = None
    # Asked when a call does not fit. Returns extra USD to grant, or 0.
    request_increase: Callable[[BudgetEnforcer, float], Awaitable[float]] | None = None
    on_record: Callable[[UsageRecord], None] | None = None
    labels: dict[str, str] = field(default_factory=dict)
    prices: dict[str, Price] | None = None
    clock: Callable[[], float] = time.monotonic

    spent_usd: float = field(default=0.0, init=False)
    reserved_usd: float = field(default=0.0, init=False)
    _crossed: set[float] = field(default_factory=set, init=False)
    _window_start: float = field(default=0.0, init=False)

    def __post_init__(self) -> None:
        self._window_start = self.clock()

    def chain(self) -> list[BudgetEnforcer]:
        links: list[BudgetEnforcer] = []
        node: BudgetEnforcer | None = self
        while node is not None:
            links.append(node)
            node = node.parent
        return links

    @property
    def remaining_usd(self) -> float:
        """What the tightest cap in the chain still allows."""
        return min(b.max_usd - b.spent_usd - b.reserved_usd for b in self.chain())

    # snippet: reserve
    async def reserve(
        self, model: str, input_tokens: int, max_output_tokens: int, provider: str = ""
    ) -> float:
        """Hold the worst-case cost of the next call, or raise BudgetExceeded."""
        price = price_for(model, provider, self.prices)
        amount = price.worst_case(input_tokens, max_output_tokens)
        for budget in self.chain():
            budget._roll_window()
            if not budget._fits(amount) and budget.request_increase is not None:
                budget.max_usd += max(0.0, await budget.request_increase(budget, amount))
        # No await between this check and the hold, so parallel agents on one
        # event loop cannot both claim the last dollar.
        for budget in self.chain():
            if not budget._fits(amount):
                raise BudgetExceeded(
                    budget.scope, budget.max_usd,
                    budget.spent_usd + budget.reserved_usd, amount,
                )
        for budget in self.chain():
            budget.reserved_usd += amount
        return amount
    # endsnippet

    def release(self, reservation: float) -> None:
        """Drop a reservation whose call failed before it was billed."""
        for budget in self.chain():
            budget.reserved_usd = max(0.0, budget.reserved_usd - reservation)

    def settle(
        self, reservation: float, model: str, usage: Usage, provider: str = ""
    ) -> float:
        """Replace a reservation with the real cost."""
        self.release(reservation)
        return self.record(model, usage, provider)

    def record(self, model: str, usage: Usage, provider: str = "") -> float:
        cost = price_for(model, provider, self.prices).cost(usage)
        labels: dict[str, str] = {}
        for budget in reversed(self.chain()):
            labels.update(budget.labels)
        for budget in self.chain():
            budget._add(cost)
            if budget.on_record is not None:
                budget.on_record(UsageRecord(model, usage, cost, labels))
        return cost

    def _fits(self, amount: float) -> bool:
        return self.spent_usd + self.reserved_usd + amount <= self.max_usd

    def _add(self, cost: float) -> None:
        self.spent_usd += cost
        for threshold in self.thresholds:
            if threshold in self._crossed:
                continue
            if self.spent_usd >= threshold * self.max_usd:
                self._crossed.add(threshold)
                if self.on_threshold is not None:
                    self.on_threshold(threshold, self)

    def _roll_window(self) -> None:
        if self.window_seconds is None:
            return
        if self.clock() - self._window_start >= self.window_seconds:
            self._window_start = self.clock()
            self.spent_usd = 0.0
            self._crossed.clear()
