"""Chapter 6: the same task 20 times, graded by the tests and not by the agent."""
import asyncio
import random

from harness.agent import arun
from harness.evals.compare import interval
from harness.tools.selector import ToolCatalog
from workshop import fix_the_bug, model, new_shop, say, shop_tools, tests_pass

RUNS = 20


def careless(success_rate, rng):
    """A model that sometimes stops early and claims to be done."""
    def make():
        good = rng.random() < success_rate

        def brain(seen):
            if not good and len(seen.calls) == 2:
                return say("Fixed. All tests pass now.")
            return fix_the_bug(seen)
        return brain
    return make


# snippet: trial
async def trial(brain) -> tuple[bool, bool]:
    """One run in a fresh copy. Returns (it says it worked, it worked)."""
    shop = new_shop()
    result = await arun(model(brain), ToolCatalog(shop_tools(shop)), "Fix the failing test.")
    return "Fixed" in result.summary, tests_pass(shop)
# endsnippet


async def main():
    rng = random.Random(3)
    for name, rate in [("prompt A", 0.70), ("prompt B", 0.80)]:
        make = careless(rate, rng)
        outcomes = [await trial(make()) for _ in range(RUNS)]
        claimed = sum(c for c, _ in outcomes)
        passed = sum(p for _, p in outcomes)
        low, high = interval(passed, RUNS)
        print(f"{name}: says fixed {claimed}/{RUNS}, really fixed {passed}/{RUNS}, "
              f"true rate between {low:.0%} and {high:.0%}")

    print("\nchance that k runs in a row all succeed")
    for rate in (0.75, 0.90, 0.99):
        print(f"  {rate:.0%} per run:", ", ".join(f"k={k} {rate**k:.0%}" for k in (1, 3, 8)))


asyncio.run(main())
