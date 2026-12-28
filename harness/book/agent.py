"""The finished agent: every part of the book that earned its place.

    uv run python book/agent.py                                   the demo, no key
    uv run --extra anthropic python book/agent.py --live --dir ~/project "Fix the tests"
"""
import argparse
import asyncio
from pathlib import Path
from uuid import uuid4

from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor

from harness.agent import IterationLimit, arun
from harness.checkpoint.store import Checkpointer
from harness.context.accountant import ContextAccountant, ContextBudget
from harness.context.compactor import Compactor
from harness.cost.enforcer import BudgetEnforcer, BudgetExceeded
from harness.memory import Memory
from harness.messages import Transcript
from harness.observability.tracing import SessionContext, setup_tracing
from harness.permissions.manager import PermissionManager, by_side_effect
from harness.sandbox import Sandbox, shell_tool
from harness.skills import find_skills, skill_index, skill_tool
from harness.tools.selector import ToolCatalog
from workshop import FIX, HERE, model, new_shop, say, use

SYSTEM = """\
You are a careful engineer. You work in the project folder through a shell.
Run the tests before and after a change. Report what you verified, and say
plainly what you did not.

Skills, load one when it fits:
{skills}

Notes from earlier sessions:
{notes}
"""


def demo_brain(seen):
    """The decisions for the demo. With --live the real model decides."""
    test = "python -m unittest 2>&1 | tail -1"
    edit = f"sed -i 's|{FIX['old']}|{FIX['new']}|' cart.py"
    steps = [test, "cat cart.py", edit, test]
    if len(seen.calls) < len(steps):
        return use("shell", command=steps[len(seen.calls)])
    return say("Fixed: the discount is now a percentage. All three tests pass.")


# snippet: assemble
async def work(task: str, project: Path, max_usd: float, session: str) -> str:
    # Beside the project, not in it: the shell must not reach notes and logs.
    state = project.parent / f".{project.name}-agent"
    state.mkdir(exist_ok=True)
    traces = (state / "traces.jsonl").open("a", encoding="utf-8")       # Chapter 5
    setup_tracing(exporter=SimpleSpanProcessor(ConsoleSpanExporter(
        out=traces, formatter=lambda span: span.to_json(indent=None) + "\n")))
    llm = model(demo_brain)                                            # Chapter 3
    memory = Memory(state / "memory")                                  # Chapter 12
    skills = find_skills(HERE / "skills")                              # Chapter 14
    tools = [shell_tool(Sandbox(project)),                             # Chapter 8
             skill_tool(skills), *memory.as_tools()]
    accountant = ContextAccountant(budget=ContextBudget(window_size=200_000))
    budget = BudgetEnforcer(                                           # Chapter 20
        max_usd, on_threshold=lambda share, _b: print(f"[{share:.0%} of the budget used]"))
    store = Checkpointer(state / "sessions.db")                        # Chapter 18
    saved = await store.load_latest(session)

    try:
        result = await arun(
            llm, ToolCatalog(tools), task,
            system=SYSTEM.format(skills=skill_index(skills), notes=memory.index()),
            transcript=Transcript.from_dict(saved["transcript"]) if saved else None,
            permission_manager=PermissionManager(                      # Chapter 9
                by_side_effect(write="allow")),  # writes stay inside the project
            accountant=accountant, compactor=Compactor(accountant, llm),  # Chapter 11
            budget_enforcer=budget, checkpointer=store, session_id=session,
            session_context=SessionContext(), max_iterations=100,
            on_tool_call=lambda c: print(f"-> {c.name} {next(iter(c.args.values()), '')}"),
            on_tool_result=lambda r: print("   " + r.content.replace("\n", "\n   ")),
        )
    except (BudgetExceeded, IterationLimit) as stop:
        return f"[stopped: {stop}. Continue with --session {session}]"
    ending = "" if result.stop_reason == "end_turn" else f" [{result.stop_reason}]"
    return f"{result.summary}{ending}\n[{result.iterations_used} turns, ${budget.spent_usd:.4f}]"
# endsnippet


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("task", nargs="?", default="A test fails. Find the bug and fix it.")
    cli.add_argument("--dir", type=Path)
    cli.add_argument("--budget", type=float, default=1.00, help="US dollars")
    cli.add_argument("--session", default=uuid4().hex[:8], help="name of a session to continue")
    cli.add_argument("--live", action="store_true")
    options = cli.parse_args()
    print(asyncio.run(work(options.task, (options.dir or new_shop()).resolve(),
                           options.budget, options.session)))
