"""Chapter 4: six bad tool calls and a good one. None of them crashes the agent."""
import asyncio

from harness.tools.registry import ToolRegistry
from workshop import FIX, new_shop, shop_tools

CALLS = [
    ("the name is wrong", "read_fil", {"path": "cart.py"}),
    ("an argument is missing", "read_file", {}),
    ("the type is wrong", "read_file", {"path": 7}),
    ("the file does not exist", "read_file", {"path": "basket.py"}),
    ("the path leaves the project", "read_file", {"path": "../../etc/passwd"}),
    ("the text to replace is gone", "edit_file", FIX | {"old": "sum(price)"}),
    ("a good call", "edit_file", FIX),
]


async def main():
    registry = ToolRegistry(shop_tools(new_shop()))
    for number, (label, name, args) in enumerate(CALLS):
        result = await registry.adispatch(name, args, f"call-{number}")
        print(f"{label}\n  {'error' if result.is_error else 'ok   '} {result.content}")

    print("the same call again and again")
    for number in range(3):
        result = await registry.adispatch("run_tests", {}, f"again-{number}")
        print(f"  {'error' if result.is_error else 'ok   '} {result.content}")


asyncio.run(main())
