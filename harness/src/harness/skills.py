"""Skills: instructions that load only when a task needs them (Chapter 14)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .tools.base import Tool
from .tools.decorator import tool


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    folder: Path


# snippet: skills
def find_skills(root: Path) -> dict[str, Skill]:
    """Read only the header of every SKILL.md below `root`."""
    skills: dict[str, Skill] = {}
    for path in sorted(root.glob("*/SKILL.md")):
        _, header, _ = path.read_text(encoding="utf-8").split("---\n", 2)
        fields = dict(line.split(": ", 1) for line in header.strip().splitlines())
        skills[fields["name"]] = Skill(fields["name"], fields["description"], path.parent)
    return skills


def skill_index(skills: dict[str, Skill]) -> str:
    """One line per skill for the system prompt."""
    return "\n".join(f"- {s.name}: {s.description}" for s in skills.values())


def skill_tool(skills: dict[str, Skill]) -> Tool:
    @tool(side_effects={"read"})
    def load_skill(name: str, file: str = "SKILL.md") -> str:
        """Load the instructions of a skill, or one of the files it mentions.

        name: a skill from the list in the system prompt.
        file: a file inside the skill folder.
        """
        if name not in skills:
            raise ValueError(f"no skill {name!r}. Available: {sorted(skills)}")
        folder = skills[name].folder.resolve()
        path = (folder / file).resolve()
        if not path.is_relative_to(folder):
            raise ValueError("file must be inside the skill folder")
        return path.read_text(encoding="utf-8")

    return load_skill
# endsnippet
