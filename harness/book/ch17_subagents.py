"""Chapter 17: four long logs, read by one agent or by four helpers."""
import asyncio

from harness.agent import arun
from harness.cost.enforcer import BudgetEnforcer, BudgetExceeded
from harness.subagents.spawner import SubagentSpawner
from harness.subagents.subagent import SubagentSpec
from harness.tools.decorator import async_tool
from harness.tools.selector import ToolCatalog
from workshop import StandIn, say, use

LOGS = ["web", "queue", "database", "mail"]


@async_tool(side_effects={"read"})
async def read_log(name: str, page: int) -> str:
    """Read one page of a log."""
    found = "disk full at 03:12\n" if (name, page) == ("database", 2) else ""
    return found + f"{name} page {page} line\n" * 300


CATALOG = ToolCatalog([read_log])


def reader(seen):
    """Reads three pages of every log named in the task."""
    names = [n for n in LOGS if n in seen.user[0]]
    pages = [(n, p) for n in names for p in range(3)]
    if len(seen.calls) < len(pages):
        name, page = pages[len(seen.calls)]
        return use("read_log", name=name, page=page)
    hit = any("disk full" in r for r in seen.results)
    return say("database: disk full at 03:12" if hit else f"{', '.join(names)}: nothing unusual")


async def alone():
    budget = BudgetEnforcer(max_usd=1)
    run = await arun(StandIn(reader), CATALOG, "Check the logs: " + ", ".join(LOGS),
                     budget_enforcer=budget)
    return run.iterations_used, len(str(run.transcript.to_dict())) // 4, budget.spent_usd


async def with_helpers():
    budget = BudgetEnforcer(max_usd=1)  # one purse for everyone
    spawner = SubagentSpawner(StandIn(reader), CATALOG, budget_enforcer=budget)
    reports = await asyncio.gather(*(
        spawner.spawn(SubagentSpec(
            objective=f"Check the {name} log for errors.",
            output_format="One line: log name, then the error or 'nothing unusual'.",
            tools_allowed=["read_log"], max_iterations=6))
        for name in LOGS))
    notes = "\n".join(r.summary for r in reports)
    lead = StandIn(lambda seen: say("The database disk was full at 03:12."))
    run = await arun(lead, ToolCatalog([]), "What went wrong?\n" + notes, budget_enforcer=budget)
    turns = max(r.iterations_used for r in reports) + run.iterations_used
    return turns, len(str(run.transcript.to_dict())) // 4, budget.spent_usd


async def main():
    print(f"{'':14}{'turns to wait':>14}{'main context':>14}{'cost':>9}")
    for label, way in {"one agent": alone, "four helpers": with_helpers}.items():
        turns, context, cost = await way()
        print(f"{label:14}{turns:>14}{context:>14,}{cost:>9.4f}")

    small = BudgetEnforcer(max_usd=0.09)
    spawner = SubagentSpawner(StandIn(reader), CATALOG, budget_enforcer=small)
    spec = SubagentSpec("Check the web log.", "One line.", ["read_log"])
    results = await asyncio.gather(*(spawner.spawn(spec) for _ in range(4)),
                                   return_exceptions=True)
    stopped = sum(isinstance(r, BudgetExceeded) for r in results)
    print(f"\nfour helpers, $0.09 together: {stopped} stopped, ${small.spent_usd:.4f} spent")


asyncio.run(main())
