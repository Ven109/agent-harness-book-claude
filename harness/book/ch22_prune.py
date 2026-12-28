"""Chapter 22: remove one part at a time and see who notices."""
import asyncio
import random

from harness.evals.ablation import ablate
from harness.evals.runner import EvalResult

# Invented effects: what each part adds to the pass rate, and to the cost.
EFFECT = {
    "tests as judge": (0.25, 0.04),
    "skills": (0.12, 0.01),
    "planner": (0.00, 0.09),
    "long system prompt": (-0.04, 0.03),
}


async def run_suite(parts):
    """200 simulated tasks. Replace this with your eval runner."""
    rng = random.Random(1)  # the same tasks for every variant
    success = 0.55 + sum(EFFECT[p][0] for p in parts)
    cost = 0.10 + sum(EFFECT[p][1] for p in parts)
    return [EvalResult(str(i), rng.random() < success, [], "", 0, 0, 0.0, cost)
            for i in range(200)]


async def main():
    print(f"{'without':22}{'pass rate':>10}{'cost per success':>18}")
    for row in await ablate(frozenset(EFFECT), run_suite):
        print(f"{row.removed:22}{row.pass_rate:>10.0%}{row.cost_per_success:>18.3f}")


asyncio.run(main())
