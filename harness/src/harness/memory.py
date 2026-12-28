"""Notes that outlive a session (Chapter 12).

One small JSON file per topic. Every new session sees only the index, one line
per note, and opens a note when it needs it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from .tools.base import Tool
from .tools.decorator import tool

INDEX_LIMIT = 50


@dataclass(frozen=True)
class Note:
    topic: str
    summary: str
    text: str
    source: str
    written: str


# snippet: memory
@dataclass
class Memory:
    root: Path

    def write(self, note: Note) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self._path(note.topic).write_text(json.dumps(asdict(note), indent=2), encoding="utf-8")

    def read(self, topic: str) -> Note:
        return Note(**json.loads(self._path(topic).read_text(encoding="utf-8")))

    def notes(self) -> list[Note]:
        return [self.read(p.stem) for p in sorted(self.root.glob("*.json"))]

    def index(self) -> str:
        """The only part that enters every session, so it has to stay short."""
        lines = [f"- {n.topic}: {n.summary} ({n.written})" for n in self.notes()]
        hidden = len(lines) - INDEX_LIMIT
        if hidden > 0:
            lines = [*lines[:INDEX_LIMIT], f"- ({hidden} more, not shown)"]
        return "\n".join(lines) or "(no notes yet)"

    def review(self, still_true: Callable[[Note], bool]) -> list[str]:
        """Delete every note that no longer holds. Returns their topics."""
        wrong = [n.topic for n in self.notes() if not still_true(n)]
        for topic in wrong:
            self._path(topic).unlink()
        return wrong

    def _path(self, topic: str) -> Path:
        # The model chooses the topic, so it must not be able to leave the folder.
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}", topic):
            raise ValueError("topic: use lowercase letters, digits and dashes")
        return self.root / f"{topic}.json"
    # endsnippet

    def as_tools(self, today: Callable[[], date] = date.today) -> list[Tool]:
        @tool(side_effects={"read"})
        def memory_read(topic: str) -> str:
            """Read one note from earlier sessions.

            topic: a topic from the index in the system prompt.
            """
            note = self.read(topic)
            return f"{note.text}\n[source: {note.source}; written {note.written}]"

        @tool(side_effects={"write"})
        def memory_write(topic: str, summary: str, text: str, source: str) -> str:
            """Save something a later session will need and cannot find easily.

            topic: short name, lowercase with dashes. An existing note is replaced.
            summary: one line for the index.
            text: the note itself.
            source: how you know this, such as a command you ran.
            """
            if "\n" in summary or len(summary) > 120:
                raise ValueError("summary: one line, at most 120 characters")
            self.write(Note(topic, summary, text, source, today().isoformat()))
            return f"saved {topic}"

        return [memory_read, memory_write]
