"""Token prices and the one function that turns usage into dollars (Ch 18).

Prices live in `pricing.json`, dated and sourced. The book's calculators and
its price table read the same file, so the three cannot drift apart.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib.resources import files


@dataclass(frozen=True)
class Usage:
    """Tokens billed for one model call.

    `input_tokens` is the whole prompt. `cache_read_tokens` and
    `cache_write_tokens` are subsets of it. Providers disagree on this
    (Anthropic reports the uncached remainder, OpenAI reports the total), so
    the adapters normalize to the total before anything reaches this class.
    """

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    @property
    def uncached_tokens(self) -> int:
        cached = self.cache_read_tokens + self.cache_write_tokens
        return max(0, self.input_tokens - cached)


@dataclass(frozen=True)
class Price:
    """USD per million tokens."""

    input: float
    output: float
    cache_read: float
    cache_write: float  # 0 means the provider does not charge for writes
    long_context_above: int | None = None
    long_context: Price | None = None

    def for_prompt(self, input_tokens: int) -> Price:
        """Some models charge the whole request more past a prompt length."""
        if (
            self.long_context is not None
            and self.long_context_above is not None
            and input_tokens > self.long_context_above
        ):
            return self.long_context
        return self

    # snippet: price_cost
    def cost(self, usage: Usage) -> float:
        p = self.for_prompt(usage.input_tokens)
        write_rate = p.cache_write or p.input
        return (
            usage.uncached_tokens * p.input
            + usage.cache_read_tokens * p.cache_read
            + usage.cache_write_tokens * write_rate
            + usage.output_tokens * p.output
        ) / 1_000_000
    # endsnippet

    def worst_case(self, input_tokens: int, max_output_tokens: int) -> float:
        """Upper bound for a call that has not happened yet."""
        p = self.for_prompt(input_tokens)
        return (
            input_tokens * max(p.input, p.cache_write)
            + max_output_tokens * p.output
        ) / 1_000_000


def load_prices() -> dict[str, Price]:
    raw = json.loads(files("harness.cost").joinpath("pricing.json").read_text("utf-8"))
    table: dict[str, Price] = {}
    for model, row in raw["models"].items():
        long = row.get("long_context")
        table[model] = Price(
            row["input"], row["output"], row["cache_read"], row["cache_write"],
            long_context_above=long["above"] if long else None,
            long_context=Price(
                long["input"], long["output"], long["cache_read"], long["cache_write"]
            ) if long else None,
        )
    return table


FREE = Price(0.0, 0.0, 0.0, 0.0)
FREE_PROVIDERS = frozenset({"local", "mock"})
PRICES = load_prices()


def price_for(
    model: str,
    provider: str = "",
    prices: dict[str, Price] | None = None,
) -> Price:
    """Look up a model. Unknown models get the most expensive known price.

    Over-reporting an unknown model shows up on a dashboard within a day.
    Under-reporting it shows up on the invoice.
    """
    table = PRICES if prices is None else prices
    if model in table:
        return table[model]
    if provider in FREE_PROVIDERS:
        return FREE
    return max(table.values(), key=lambda p: p.output)
