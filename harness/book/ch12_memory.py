"""Chapter 12: learn something once, use it next time, delete it when it is wrong."""
import asyncio
import tempfile
from datetime import date
from pathlib import Path

from harness.agent import arun
from harness.memory import Memory
from harness.tools.decorator import tool
from harness.tools.selector import ToolCatalog
from workshop import model, say, use

memory = Memory(Path(tempfile.mkdtemp()))
command_that_works = "make check"


@tool(side_effects={"read"})
def try_command(command: str) -> str:
    """Try a command that might run the tests."""
    return "all tests pass" if command == command_that_works else f"{command}: not found"


def brain(seen):
    if "all tests pass" in seen.last:
        if "how-to-test" in seen.system:
            return say("Tests pass.")
        return use("memory_write", topic="how-to-test", summary="how to run the tests",
                   text=f"Run `{command_that_works}`.", source="ran it, it worked")
    if seen.last.startswith("saved"):
        return say("Tests pass. I noted how to run them.")
    if "how-to-test" in seen.system and not seen.calls:
        return use("memory_read", topic="how-to-test")
    if seen.last.startswith("Run `"):
        return use("try_command", command=seen.last.split("`")[1])
    guesses = ["pytest", "npm test", "tox", command_that_works]
    return use("try_command", command=guesses[seen.calls.count("try_command")])


async def session(number):
    system = "Notes from earlier sessions:\n" + memory.index()
    tools = ToolCatalog([try_command, *memory.as_tools(today=lambda: date(2026, 12, 28))])
    result = await arun(model(brain), tools, "Run the tests.", system=system)
    print(f"session {number}: {result.iterations_used} turns. {result.summary}")


async def main():
    global command_that_works
    await session(1)
    print(memory.index())
    await session(2)

    command_that_works = "just test"  # the project changed, the note did not
    removed = memory.review(
        lambda note: try_command.run(command=note.text.split("`")[1]) == "all tests pass")
    print("review removed:", removed)
    await session(3)
    print(memory.read("how-to-test").text)


asyncio.run(main())
