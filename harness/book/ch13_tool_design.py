"""Chapter 13: the same question with two sets of tools."""
import asyncio
import json

from harness.agent import arun
from harness.tools.decorator import tool
from harness.tools.selector import ToolCatalog
from workshop import model, say, use, use_all

CUSTOMERS = [{"id": f"cus_{i:03}", "name": f"Customer {i}", "created": "2024-01-01",
              "locale": "de_DE", "metadata": {}, "default_source": None} for i in range(12)]
INVOICES = [{"id": f"inv_{i:03}", "customer": f"cus_{i % 12:03}", "amount": 40 + i,
             "days_late": 35 if i in (5, 29) else 0, "metadata": {}, "lines": ["..."] * 8}
            for i in range(60)]


# The API, passed on one to one.
@tool(side_effects={"read"})
def list_customers() -> str:
    """GET /customers"""
    return json.dumps(CUSTOMERS)


@tool(side_effects={"read"})
def list_invoices(customer: str) -> str:
    """GET /invoices?customer="""
    return json.dumps([i for i in INVOICES if i["customer"] == customer])


# snippet: good_tool
@tool(side_effects={"read"})
def find_overdue_invoices(min_days_late: int = 1, limit: int = 20) -> str:
    """Find unpaid invoices that are past their due date, the oldest first.

    min_days_late: only invoices at least this many days late.
    limit: most rows to return.
    """
    late = [i for i in INVOICES if i["days_late"] >= min_days_late]
    late.sort(key=lambda i: -i["days_late"])
    rows = [f"{i['id']}  {i['customer']}  {i['amount']} EUR  {i['days_late']} days late"
            for i in late[:limit]]
    return "\n".join([f"{len(late)} overdue, showing {len(rows)}", *rows])
# endsnippet


def brain(seen):
    if "find_overdue_invoices" in seen.tools and not seen.calls:
        return use("find_overdue_invoices", min_days_late=30)
    if not seen.calls:
        return use("list_customers")
    if seen.calls == ["list_customers"]:
        return use_all(*(("list_invoices", {"customer": c["id"]}) for c in CUSTOMERS))
    return say("Two invoices are more than 30 days late: inv_005 and inv_029.")


async def main():
    for label, tools in {"API one to one": [list_customers, list_invoices],
                         "built for the task": [find_overdue_invoices]}.items():
        result = await arun(model(brain), ToolCatalog(tools),
                            "Which invoices are more than 30 days late?")
        calls = sum(len([b for b in m.blocks if hasattr(b, "args")])
                    for m in result.transcript.messages)
        print(f"{label:19} {result.iterations_used} turns, {calls:2} calls, "
              f"{result.tokens_used:6,} tokens, ${result.cost_usd:.4f}")
    print("\n" + find_overdue_invoices.run(min_days_late=30))


asyncio.run(main())
