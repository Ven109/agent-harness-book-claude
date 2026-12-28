"""Chapter 14: a skill loads when it is needed, and costs one line when it is not."""
import asyncio

from harness.agent import arun
from harness.skills import find_skills, skill_index, skill_tool
from harness.tools.selector import ToolCatalog
from workshop import HERE, model, say, shop_tools, new_shop, use

TASK = "Write the release note for version 1.4. We fixed the discount bug in cart.py."


def brain(seen):
    if "release-notes" in seen.system and not seen.calls:
        return use("load_skill", name="release-notes")
    if "Write for shop owners" in seen.last:
        return say("Version 1.4\nFixed: discounts are now taken as a percentage.\n"
                   "Please check invoices from the last 30 days.")
    return say("## v1.4\n- fix total() in cart.py")


# snippet: check
def problems(note: str) -> list[str]:
    """The rules of the skill, as a test."""
    lines = note.splitlines()
    found = []
    if lines[0] != "Version 1.4":
        found.append("first line")
    warning = "Please check invoices from the last 30 days."
    changes = lines[1:-1] if lines[-1] == warning else lines[1:]
    if not all(line.startswith(("Fixed: ", "New: ", "Changed: ")) for line in changes):
        found.append("line format")
    if ".py" in note or "()" in note:
        found.append("code names")
    if lines[-1] != warning:
        found.append("invoice warning")
    return found
# endsnippet


async def main():
    skills = find_skills(HERE / "skills")
    body = (skills["release-notes"].folder / "SKILL.md").read_text()
    print(f"in every prompt: {len(skill_index(skills)) // 4} tokens, "
          f"when loaded: {len(body) // 4} tokens\n")
    for label, available in {"without skill": {}, "with skill": skills}.items():
        system = "You help run a shop."
        tools = shop_tools(new_shop())
        if available:
            system += "\nSkills, load one when it fits:\n" + skill_index(available)
            tools.append(skill_tool(available))
        result = await arun(model(brain), ToolCatalog(tools), TASK, system=system)
        print(f"{label}: broken rules {problems(result.summary)}")
        print("  " + result.summary.replace("\n", "\n  "))


asyncio.run(main())
