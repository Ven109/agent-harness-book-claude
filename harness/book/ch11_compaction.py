"""Chapter 11: a summary forgets a rule. Keeping the user's words saves it."""
import asyncio

from harness.context.accountant import ContextAccountant, ContextBudget
from harness.context.compactor import SUMMARY_PREFIX, Compactor
from harness.messages import Message, TextBlock, ToolCall, ToolResult, Transcript
from workshop import StandIn, say

RULE = "One more thing: never change the tests."


def long_session() -> Transcript:
    chat = Transcript(system="You fix bugs.")
    chat.append(Message.user_text("Make the import faster."))
    for step in range(12):
        chat.append(Message.assistant_tool_call(ToolCall(f"c{step}", "read_log", {"page": step})))
        chat.append(Message.tool_result(ToolResult(f"c{step}", "log line\n" * 300)))
        if step == 3:
            chat.append(Message.assistant_text("The slow part is the price lookup."))
            chat.append(Message.user_text(RULE))
    return chat


def typical_summary(seen):
    """Keeps the goal and the findings, drops the rule about how to work."""
    return say("Goal: faster import. Found: the price lookup runs once per row. "
               "Next: load all prices once.")


async def main():
    chat = long_session()
    accountant = ContextAccountant(budget=ContextBudget(window_size=10_000, headroom=1_000))
    before = accountant.snapshot(chat)
    compactor = Compactor(accountant, StandIn(typical_summary))
    await compactor.compact_if_needed(chat, tools=[])
    after = accountant.snapshot(chat)

    print(f"before: {before.total_used} tokens ({before.state})")
    print(f"after:  {after.total_used} tokens ({after.state})\n")
    texts = [b.text for m in chat.messages for b in m.blocks if isinstance(b, TextBlock)]
    summary = next(t for t in texts if t.startswith(SUMMARY_PREFIX))
    print("rule in the summary:     ", "tests" in summary)
    print("rule in the conversation:", RULE in texts, "\n")
    for text in texts:
        print(">", text.replace("\n", "\n  "))


asyncio.run(main())
