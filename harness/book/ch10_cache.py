"""Chapter 10: three ways to handle the same 30 turns, and what they cost."""
import asyncio
from dataclasses import replace

from harness.cost.pricing import Usage, price_for
from harness.messages import Message, ToolCall, ToolResult, Transcript
from workshop import StandIn, say

TURNS, KEEP = 30, 3
PRICE = price_for("claude-sonnet-5-6")


async def session(changing_system=False, hide_old_results=False):
    llm = StandIn(lambda seen: say("next step", thinking=300))
    chat = Transcript(system="You work on a large project. " * 100)
    chat.append(Message.user_text("Find out why the import is slow."))
    calls = []
    for turn in range(TURNS):
        if changing_system:
            chat.system = f"Time: 12:{turn:02d}. " + "You work on a large project. " * 100
        calls.append((await llm.acomplete(chat, tools=[])).usage)
        chat.append(Message.assistant_tool_call(ToolCall(f"c{turn}", "read_log", {"page": turn})))
        chat.append(Message.tool_result(ToolResult(f"c{turn}", f"log page {turn}. " + "x" * 6_000)))
        if hide_old_results and turn >= KEEP:
            old = f"c{turn - KEEP}"
            chat.messages = [
                Message.tool_result(ToolResult(old, "[old result removed]"))
                if m.blocks[0] == ToolResult(old, f"log page {turn - KEEP}. " + "x" * 6_000) else m
                for m in chat.messages
            ]
    return calls


async def main():
    print(f"{'':24}{'input tokens':>13}{'from cache':>12}{'no cache':>10}{'cache':>8}")
    for label, options in {
        "append only": {},
        "clock in the prompt": {"changing_system": True},
        "remove old results": {"hide_old_results": True},
    }.items():
        calls = await session(**options)
        tokens = sum(c.input_tokens for c in calls)
        cached = sum(c.cache_read_tokens for c in calls)
        full = sum(PRICE.cost(Usage(c.input_tokens, c.output_tokens)) for c in calls)
        real = sum(PRICE.cost(replace(c)) for c in calls)
        print(f"{label:24}{tokens:>13,}{cached / tokens:>12.0%}{full:>10.2f}{real:>8.2f}")


asyncio.run(main())
