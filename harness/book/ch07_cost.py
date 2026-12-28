"""Chapter 7: what one solved task costs, not what one call costs."""
import asyncio

from harness.agent import arun
from harness.cost.enforcer import BudgetEnforcer
from harness.cost.pricing import Usage, price_for
from harness.tools.selector import ToolCatalog
from workshop import fix_the_bug, model, new_shop, shop_tools

SETUPS = {  # assumed success rates: measure yours with Chapter 6
    "claude-haiku-5-5": 0.60,
    "claude-sonnet-5-6": 0.85,
    "claude-opus-5-6": 0.95,
}
PERSON = 4.00  # what it costs when a person has to finish a failed task


async def bill(name):
    """Run the task once and return every call's usage."""
    calls = []
    budget = BudgetEnforcer(max_usd=1.00, on_record=lambda r: calls.append(r.usage))
    await arun(model(fix_the_bug, name), ToolCatalog(shop_tools(new_shop())),
               "A test fails. Find the bug and fix it.", budget_enforcer=budget)
    return calls


async def main():
    calls = await bill("claude-sonnet-5-6")
    total = Usage(*(sum(getattr(c, f) for c in calls) for f in (
        "input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")))
    price = price_for("claude-sonnet-5-6")
    print(f"{len(calls)} calls; last prompt {calls[-1].input_tokens} tokens, "
          f"paid for {total.input_tokens}")
    print(f"without cache ${price.cost(Usage(total.input_tokens, total.output_tokens)):.4f}, "
          f"with cache ${price.cost(total):.4f}\n")

    print(f"{'model':18} {'per run':>9} {'per solved':>11} {'with people':>12}")
    for name, success in SETUPS.items():
        run = sum(price_for(name).cost(c) for c in await bill(name))
        print(f"{name:18} {run:>9.5f} {run / success:>11.5f} "
              f"{run + (1 - success) * PERSON:>12.2f}")


asyncio.run(main())
