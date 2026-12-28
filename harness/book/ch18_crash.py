"""Chapter 18: kill the process in the worst moment, then carry on."""
import asyncio
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from harness.agent import arun
from harness.checkpoint.store import Checkpointer
from harness.messages import Transcript
from harness.tools.decorator import tool
from harness.tools.selector import ToolCatalog
from workshop import model, say, use

folder = Path(os.environ.get("CRASH_DIR") or tempfile.mkdtemp())
crash = os.environ.get("CRASH_AT")
bank = folder / "bank.txt"  # the outside world: it does not forget


@tool(side_effects={"mutate"})
def pay(invoice: str, amount: int) -> str:
    """Pay an invoice."""
    with bank.open("a") as f:
        f.write(f"{invoice} {amount}\n")
    if crash == "during the call":
        os._exit(1)  # the money is gone, and nobody has written that down
    return f"paid {amount} EUR"


@tool(side_effects={"read"})
def list_payments() -> str:
    """Ask the bank which payments went through."""
    return bank.read_text() if bank.exists() else "none"


def brain(seen):
    if "outcome is unknown" in seen.last:
        return use("list_payments")
    if "inv_7 90" in seen.last or "paid 90" in seen.last:
        return say("Invoice inv_7 is paid.")
    return use("pay", invoice="inv_7", amount=90)


def after_result(result):
    if crash == "before saving":
        os._exit(1)  # the call has finished, the checkpoint has not
    print("  tool says:", result.content.strip())


async def agent():
    store = Checkpointer(folder / "session.db")
    saved = await store.load_latest("s1")
    transcript = Transcript.from_dict(saved["transcript"]) if saved else None
    result = await arun(
        model(brain), ToolCatalog([pay, list_payments]),
        "Continue." if saved else "Pay invoice inv_7, 90 EUR.",
        transcript=transcript, checkpointer=store, session_id="s1", on_tool_result=after_result,
    )
    print("  agent says:", result.summary)


def demo():
    for moment in ("before saving", "during the call"):
        env = os.environ | {"CRASH_DIR": tempfile.mkdtemp()}
        script = [sys.executable, __file__]
        first = subprocess.run(script, env=env | {"CRASH_AT": moment})
        print(f"crash {moment} (exit code {first.returncode}), restart:", flush=True)
        subprocess.run(script, env=env | {"CRASH_AT": "never"}, check=True)
        payments = Path(env["CRASH_DIR"], "bank.txt").read_text().splitlines()
        print("  payments at the bank:", len(payments), flush=True)


if crash:
    asyncio.run(agent())
else:
    demo()
