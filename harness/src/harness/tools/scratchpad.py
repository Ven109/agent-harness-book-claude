"""Scratchpad — durable per-session key/value state exposed as tools (Chapter 12).

The scratchpad is a filesystem-backed key/value store that survives
compaction, process restarts, and session boundaries. It is exposed to the
model as three tools: `scratchpad_write`, `scratchpad_read`, and
`scratchpad_list`. The `Scratchpad` instance is captured by closure so it
never enters the global namespace.

Keys are strictly sanitized. Any key containing `..`, a path separator
(`/` or `\\`), or any character outside `[A-Za-z0-9_-]` is rejected with a
clear error — this is the security boundary that prevents path-traversal
attacks via the scratchpad interface.
"""

from __future__ import annotations

import os
from pathlib import Path

from .base import Tool
from .decorator import tool


_KEY_ALLOWED = set(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
)


class Scratchpad:
    """Durable per-session key-value store, exposed to the agent as tools."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        if not isinstance(key, str) or not key:
            raise ValueError("key must be a non-empty string")
        # reject traversal outright, before per-character checks
        if ".." in key or "/" in key or "\\" in key or os.sep in key:
            raise ValueError(
                f"invalid key {key!r}: path separators and '..' are not allowed"
            )
        for ch in key:
            if ch not in _KEY_ALLOWED:
                raise ValueError(
                    f"invalid key {key!r}: use [A-Za-z0-9_-]+ only"
                )
        candidate = (self.root / f"{key}.txt").resolve()
        root_resolved = self.root.resolve()
        try:
            candidate.relative_to(root_resolved)
        except ValueError as e:
            raise ValueError(
                f"invalid key {key!r}: escapes scratchpad root"
            ) from e
        return candidate

    def write(self, key: str, content: str) -> str:
        path = self._path(key)
        path.write_text(content, encoding="utf-8")
        return f"wrote {len(content)} chars to scratchpad[{key}]"

    def read(self, key: str) -> str:
        path = self._path(key)
        if not path.exists():
            raise KeyError(f"scratchpad[{key}] not found")
        return path.read_text(encoding="utf-8")

    def list(self) -> list[str]:
        return sorted(p.stem for p in self.root.glob("*.txt") if p.is_file())

    def as_tools(self) -> list[Tool]:
        """Return the three `Tool` instances that expose this scratchpad.

        The `Scratchpad` is captured by closure; callers don't need to hold
        a reference to it once the tools are registered.
        """
        pad = self

        @tool(side_effects={"write", "filesystem"})
        def scratchpad_write(key: str, content: str) -> str:
            """Store a value in the scratchpad under the given key.

            key: alphanumeric, dashes, underscores only. No slashes, no dots, no `..`.
            content: any string; overwrites any existing value for this key.
            Side effects: writes one file to the scratchpad directory.

            Use this for plans, discovered facts, and decisions that should
            survive the context window. Write once, read on demand.
            """
            return pad.write(key, content)

        @tool(side_effects={"read", "filesystem"})
        def scratchpad_read(key: str) -> str:
            """Retrieve a value from the scratchpad.

            key: the key used when writing.
            Returns the stored content, or an error if the key is not found.
            Side effects: reads one file.
            """
            return pad.read(key)

        @tool(side_effects={"read", "filesystem"})
        def scratchpad_list() -> str:
            """List keys currently in the scratchpad.

            Returns a newline-separated list of keys, or `(empty)` if none.
            Side effects: reads the scratchpad directory.

            Use this at the start of a session to discover what prior
            agents (or you, on an earlier turn) have stored.
            """
            keys = pad.list()
            return "\n".join(keys) if keys else "(empty)"

        return [scratchpad_write, scratchpad_read, scratchpad_list]
