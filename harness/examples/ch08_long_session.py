"""Drives the agent through enough tool calls that compaction fires.

On macOS the book's Linux-specific paths (/proc/cpuinfo, /var/log/dmesg)
don't exist; we use mac-available equivalents and tighten the context
budget so the red threshold is crossed within a single session.

Run:
    uv run examples/ch08_long_session.py

Requires a local OpenAI-compatible server on http://localhost:8000/v1
(Ollama, vLLM, llama.cpp, LM Studio). LocalProvider from Chapter 3 points
AsyncOpenAI at that endpoint.

What to watch for:
    - Utilization bar walks green -> yellow -> red
    - The moment the bar goes red, `compacted: ...` appears in the log
    - The very next snapshot in the SAME turn shows the bar back down
      (that's §8.5's post-compaction re-snapshot doing its job)
"""

import asyncio
import json
import logging

from harness.agent import arun
from harness.context.accountant import ContextAccountant, ContextBudget
from harness.context.compactor import Compactor
from harness.messages import ToolCall, ToolResult
from harness.providers.base import TextDelta
from harness.providers.local import LocalProvider
from harness.tools.selector import ToolCatalog
from harness.tools.std import bash, calc, read_file_viewport


TASK = (
    "Investigate this machine. Read the files /etc/hosts, /etc/shells, "
    "/etc/passwd, and /System/Library/CoreServices/SystemVersion.plist. "
    "Run `df -h`, `uptime`, and `ls -la /Users`. Then summarize in about "
    "150 words what you learned about this machine."
)


def show(snap) -> None:
    filled = int(snap.utilization * 40)
    bar = "█" * filled + "░" * (40 - filled)
    color = {"green": "\033[92m", "yellow": "\033[93m", "red": "\033[91m"}[snap.state]
    reset = "\033[0m"
    print(f"{color}[ctx {bar}] {snap.utilization * 100:5.1f}% {snap.state}{reset}")


def stream_to_stdout(event) -> None:
    if isinstance(event, TextDelta):
        print(event.text, end="", flush=True)


def on_tool_call(call: ToolCall) -> None:
    args = json.dumps(call.args, ensure_ascii=False)
    if len(args) > 120:
        args = args[:117] + "..."
    print(f"  ⚙ {call.name}({args})", flush=True)


def on_tool_result(result: ToolResult) -> None:
    marker = "✗" if result.is_error else "✓"
    preview = result.content.replace("\n", " ").strip()
    if len(preview) > 100:
        preview = preview[:97] + "..."
    print(f"  {marker} {preview}", flush=True)


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="\033[96m%(levelname)s %(name)s: %(message)s\033[0m",
    )

    provider = LocalProvider()
    catalog = ToolCatalog(tools=[calc, read_file_viewport, bash])

    # Deliberately tight budget so the red threshold is reachable on a
    # single investigation. A real 200K-token window wouldn't produce
    # visible compaction in a 5-tool-call demo.
    budget = ContextBudget(
        window_size=8_000,
        headroom=1_000,
        yellow_threshold=0.60,
        red_threshold=0.80,
    )
    accountant = ContextAccountant(budget=budget)
    compactor = Compactor(
        accountant,
        provider,
        keep_recent_results=2,
        keep_recent_turns_on_summary=4,
    )

    print("--- agent run start ---\n", flush=True)
    try:
        result = await arun(
            provider=provider,
            catalog=catalog,
            user_message=TASK,
            accountant=accountant,
            compactor=compactor,
            on_event=stream_to_stdout,
            on_snapshot=show,
            on_tool_call=on_tool_call,
            on_tool_result=on_tool_result,
        )
    except Exception as e:
        print(f"\n--- arun raised: {type(e).__name__}: {e} ---", flush=True)
        raise

    print(
        f"\n\n--- agent run finished ---\n"
        f"[{result.iterations_used} turns, {result.tokens_used} tokens]\n"
        f"{result.summary}"
    )


if __name__ == "__main__":
    asyncio.run(main())
