"""Chapter 15: 200 tools, reached in three ways."""
import asyncio

from harness.agent import arun
from harness.tools.base import Tool
from harness.tools.gateway import tool_gateway
from harness.tools.registry import ToolRegistry
from harness.tools.selector import ToolCatalog
from workshop import StandIn, say, use

AREAS = ["invoice", "customer", "shipment", "refund", "stock", "supplier", "coupon", "tax"]
ACTIONS = [f"{verb}_{detail}" for verb in ("find", "create", "update", "archive", "export")
           for detail in ("record", "history", "report", "label", "note")]


def make(area, action):
    return Tool(
        name=f"{area}_{action}",
        description=f"{action.replace('_', ' ').capitalize()} for a {area}. " + "Details. " * 12,
        input_schema={"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
        run=lambda id: f"{area} {id}: ok " + "." * 400, side_effects=frozenset({"read"}),
    )


ALL = [make(area, action) for area in AREAS for action in ACTIONS]
STEPS = [f"{area}_find_record" for area in AREAS]


def direct(seen):
    """Eight different lookups, one after another."""
    if len(seen.calls) == len(STEPS):
        return say("All eight records are fine.")
    return use(STEPS[len(seen.calls)], id="7")


def through_gateway(seen):
    done = seen.calls.count("call_tool")
    if done == len(STEPS):
        return say("All eight records are fine.")
    if not seen.calls:  # one search finds the naming pattern
        return use("search_tools", query="find record", limit=8)
    return use("call_tool", name=STEPS[done], arguments={"id": "7"})


class PickPerTurn(ToolCatalog):
    """Sends a new selection every turn, based on what comes next."""

    def select(self, query, k=7, must_include=None):
        name = STEPS[min(self.turn, len(STEPS) - 1)]
        self.turn += 1
        return super().select(name.replace("_", " "), k=k, must_include={name})


async def main():
    print(f"{'':24}{'turns':>6}{'tokens':>10}{'cost':>9}")
    rotating = PickPerTurn(ALL)
    rotating.turn = 0
    gateway = tool_gateway(ToolCatalog(ALL), ToolRegistry(ALL))
    for label, catalog, brain, k in [
        ("all 200 every turn", ToolCatalog(ALL), direct, 200),
        ("7 new ones every turn", rotating, direct, 7),
        ("search and call", ToolCatalog(gateway), through_gateway, 7),
    ]:
        r = await arun(StandIn(brain), catalog, "Check record 7 in every area.",
                       tools_per_turn=k)
        print(f"{label:24}{r.iterations_used:>6}{r.tokens_used:>10,}{r.cost_usd:>9.4f}")


asyncio.run(main())
