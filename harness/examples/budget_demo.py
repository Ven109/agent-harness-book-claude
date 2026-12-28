"""A runaway loop with and without a budget. No API key needed (Ch 8, 20).

    uv run python examples/budget_demo.py
"""
import asyncio

from harness.agent import IterationLimit, arun
from harness.cost.enforcer import BudgetEnforcer, BudgetExceeded
from harness.providers.base import ProviderResponse, ToolCallRef
from harness.providers.mock import MockProvider
from harness.tools.decorator import tool
from harness.tools.selector import ToolCatalog


@tool(side_effects={"read"})
def search(query: str) -> str:
    """Search for something. Never finds it."""
    return "no results"


def runaway() -> MockProvider:
    """Each turn searches again, with a prompt that keeps growing."""
    provider = MockProvider([
        ProviderResponse(
            tool_calls=(ToolCallRef(id=str(i), name="search", args={"query": f"try {i}"}),),
            input_tokens=5_000 * (i + 1), output_tokens=500, stop_reason="tool_use",
        )
        for i in range(200)
    ])
    provider.name, provider.model = "anthropic", "claude-opus-5-6"  # bill it like Opus
    return provider


async def main() -> None:
    for cap in (float("inf"), 0.50):
        budget = BudgetEnforcer(max_usd=cap)
        try:
            await arun(runaway(), ToolCatalog([search]), "find it",
                       budget_enforcer=budget, max_iterations=40)
        except (IterationLimit, BudgetExceeded) as stop:
            print(f"cap ${cap}: spent ${budget.spent_usd:.2f}; {stop}")


asyncio.run(main())
