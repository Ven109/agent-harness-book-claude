"""Chapter 20: a runaway agent, ten parallel agents, and a tenant's limit."""
import asyncio

from harness.agent import IterationLimit, arun
from harness.cost.enforcer import BudgetEnforcer, BudgetExceeded
from harness.tools.decorator import async_tool
from harness.tools.selector import ToolCatalog
from workshop import StandIn, use


@async_tool(side_effects={"read"})
async def search(query: str) -> str:
    """Search for something. Never finds it."""
    return f"no match for {query}. " + "Unrelated text. " * 1_200


def endless():
    """Searches forever, with a prompt that grows by about 5,000 tokens a turn."""
    def brain(seen):
        return use("search", thinking=480, query=f"idea {len(seen.calls)}")
    return StandIn(brain, "claude-opus-5-6", cache=False)


async def run(budget, turns=40):
    try:
        await arun(endless(), ToolCatalog([search]), "Find it.",
                   budget_enforcer=budget, max_iterations=turns)
        return "finished"
    except IterationLimit:
        return "turn limit"
    except BudgetExceeded as stop:
        return f"{stop.scope} budget"


async def main():
    print("1. one runaway agent")
    for cap in (float("inf"), 0.50):
        budget = BudgetEnforcer(cap, on_threshold=lambda share, b: print(f"   {share:.0%} used"))
        why = await run(budget)
        print(f"   cap ${cap}: ${budget.spent_usd:.2f}, stopped by {why}")

    print("2. ten agents at once, $1 left for all")
    day = BudgetEnforcer(1.00, scope="day")
    reasons = await asyncio.gather(*(
        run(BudgetEnforcer(0.50, scope="task", parent=day)) for _ in range(10)))
    print(f"   ${day.spent_usd:.2f} spent, {reasons.count('day budget')} stopped by the day budget")

    print("3. who spent it")
    ledger = {}

    def book(record):
        key = (record.labels["tenant"], record.labels["feature"])
        ledger[key] = ledger.get(key, 0) + record.cost_usd

    month = BudgetEnforcer(100, scope="month", on_record=book)
    for tenant, feature, cap in [("acme", "support", 0.30), ("acme", "reports", 0.80),
                                 ("zeta", "support", 0.10)]:
        tenant_budget = BudgetEnforcer(1.00, scope="tenant", parent=month, labels={"tenant": tenant})
        await run(BudgetEnforcer(cap, parent=tenant_budget, labels={"feature": feature}))
    for (tenant, feature), cost in sorted(ledger.items(), key=lambda row: -row[1]):
        print(f"   {tenant:5} {feature:8} ${cost:.2f}")

    print("4. ask a person before giving up")
    answers = iter([0.25, 0.0])

    async def ask(budget, needed):
        extra = next(answers)
        print(f"   ${budget.spent_usd:.2f} spent, next call up to ${needed:.2f}: grant ${extra:.2f}")
        return extra

    budget = BudgetEnforcer(0.25, request_increase=ask, thresholds=())
    print(f"   stopped by {await run(budget)} at ${budget.spent_usd:.2f}")


asyncio.run(main())
