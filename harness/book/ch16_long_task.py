"""Chapter 16: two features, fresh agents, and a judge that runs the tests."""
import asyncio
import json
import subprocess
import sys

from harness.agent import arun
from harness.plans.evaluator import Verdict, generate_until_accepted
from harness.tools.selector import ToolCatalog
from workshop import FIX, model, new_shop, say, shop_tools, use

shop = new_shop()
(shop / "test_shipping.py").write_text('''import unittest

from cart import shipping


class TestShipping(unittest.TestCase):
    def test_free_from_fifty(self):
        self.assertEqual((shipping(49), shipping(50)), (5, 0))
''')
features = shop / "features.json"
features.write_text(json.dumps([
    {"feature": "The discount is a percentage", "test": "test_cart", "passes": False},
    {"feature": "Shipping costs 5 EUR, free from 50 EUR", "test": "test_shipping", "passes": False},
], indent=2))

SHIPPING = "\n\ndef shipping(amount):\n    return 0 if amount >= 50 else 5\n"


def worker(seen):
    task = seen.user[0]
    if "discount" in task:
        return say("Done.") if seen.calls else use("edit_file", **FIX)
    if "Feedback" not in task:
        return say("Done. Shipping already works.")  # a claim, and wrong
    if not seen.calls:
        return use("read_file", path="cart.py")
    if len(seen.calls) == 1:
        end = "* (1 - discount_percent / 100), 2)\n"
        return use("edit_file", path="cart.py", old=end, new=end + SHIPPING)
    return say("Done. Added the missing function.")


async def build(item, feedback):
    """A fresh agent. It knows the feature and the feedback, nothing else."""
    task = f"Build this: {item['feature']}"
    if feedback:
        task += f"\nFeedback on the last attempt: {feedback}"
    result = await arun(model(worker), ToolCatalog(shop_tools(shop)), task)
    print(f"  builder: {result.summary}")
    return result.summary


async def judge(item):
    """Looks at the software, not at what the builder says about it."""
    done = subprocess.run([sys.executable, "-B", "-m", "unittest", item["test"]],
                          cwd=shop, capture_output=True, text=True)
    errors = [line for line in done.stderr.splitlines() if "Error: " in line]
    problem = errors[-1].split(" (/")[0] if errors else ""
    print("  judge:  ", problem or "passes")
    return Verdict(done.returncode == 0, problem)


async def main():
    items = json.loads(features.read_text())
    for item in items:
        print(item["feature"])
        outcome = await generate_until_accepted(
            lambda feedback: build(item, feedback), lambda _claim: judge(item))
        item["passes"] = outcome.accepted            # only the judge decides this
        features.write_text(json.dumps(items, indent=2))  # the next session starts here
    print("\nfinished:", sum(i["passes"] for i in items), "of", len(items))


asyncio.run(main())
