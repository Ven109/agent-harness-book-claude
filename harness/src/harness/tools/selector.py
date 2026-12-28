"""ToolCatalog + BM25 tool selection (Chapter 15).

The catalog is *the* durable tool index for a session. It owns:

- a BM25 index over tool name+description,
- a `must_include` pinning mechanism,
- the `_call_history` that powers loop detection across turns.

Loop-detection state lives on the catalog, not on a per-turn
`ToolRegistry`. The registry is instantiated fresh each turn (with a
selected subset of tools) so it cannot own history: the third identical
call in a row would be the "first" call from a new registry's perspective
and the loop check would never fire. Keeping `_call_history` on the
catalog preserves the guarantee.

`rank_bm25` is imported at module import time because the selector is
always used together with the tool-loading path in chapters 12+.
"""

from __future__ import annotations

import json
import re
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Iterable

from rank_bm25 import BM25Okapi

from ..messages import TextBlock, ToolCall, Transcript
from .base import Tool
from .decorator import tool as tool_decorator


_TOKEN_RE = re.compile(r"\w+")

DEFAULT_LOOP_WINDOW = 6
DEFAULT_LOOP_THRESHOLD = 3


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _call_signature(name: str, args: dict) -> str:
    return f"{name}:{json.dumps(args, sort_keys=True, default=str)}"


@dataclass
class ToolCatalog:
    """A searchable catalog of tools plus session-wide loop-detection state."""

    tools: list[Tool] = field(default_factory=list)
    loop_window: int = DEFAULT_LOOP_WINDOW
    loop_threshold: int = DEFAULT_LOOP_THRESHOLD

    def __post_init__(self) -> None:
        if self.loop_threshold < 2:
            raise ValueError("loop_threshold must be >= 2")
        if self.loop_window < self.loop_threshold:
            raise ValueError("loop_window must be >= loop_threshold")
        self._rebuild_index()
        self._call_history: Deque[str] = deque(maxlen=self.loop_window)

    def _rebuild_index(self) -> None:
        self._by_name: dict[str, Tool] = {t.name: t for t in self.tools}
        self._tokenized = [
            _tokenize(f"{t.name} {t.description}") for t in self.tools
        ]
        self._bm25: BM25Okapi | None = (
            BM25Okapi(self._tokenized) if self._tokenized else None
        )

    @classmethod
    def from_registry(cls, registry) -> "ToolCatalog":
        """Build a catalog from an existing `ToolRegistry`.

        The registry object is expected to expose its tools as either a
        `.tools` mapping (`dict[str, Tool]`) or an iterable of `Tool`.
        """
        raw = getattr(registry, "tools", registry)
        if isinstance(raw, dict):
            tools = list(raw.values())
        else:
            tools = list(raw)
        return cls(tools=tools)

    def add(self, tool: Tool) -> None:
        if tool.name in self._by_name:
            raise ValueError(f"duplicate tool name: {tool.name}")
        self.tools.append(tool)
        self._rebuild_index()

    def get(self, name: str) -> Tool | None:
        return self._by_name.get(name)

    def all_names(self) -> list[str]:
        return list(self._by_name.keys())

    # snippet: select
    def select(
        self,
        query: str,
        k: int = 7,
        must_include: Iterable[str] | None = None,
    ) -> list[Tool]:
        """Return up to `k` tools most relevant to `query`.

        `must_include` names are always included regardless of BM25 score
        (they consume slots against `k`). Unknown names in `must_include`
        are silently skipped — they may not have been registered yet.
        """
        # Everything fits: skip ranking. BM25 scores are zero or negative on
        # tiny corpora, which used to leave the agent with no tools at all.
        if len(self.tools) <= k:
            return list(self.tools)

        must = set(must_include or ())
        pinned = [t for t in self.tools if t.name in must]

        picks: list[Tool] = list(pinned)
        seen = {t.name for t in pinned}
        remaining = max(0, k - len(picks))

        if remaining > 0 and self._bm25 is not None:
            tokens = _tokenize(query)
            if tokens:
                scores = self._bm25.get_scores(tokens)
                ranked = sorted(enumerate(scores), key=lambda ix: -ix[1])
                for i, score in ranked:
                    if remaining <= 0:
                        break
                    tool = self.tools[i]
                    if tool.name in seen:
                        continue
                    if score <= 0:
                        continue
                    picks.append(tool)
                    seen.add(tool.name)
                    remaining -= 1

        # Catalog order, not score order. The same set of tools then renders
        # to the same bytes, which prompt caching depends on.
        chosen = {t.name for t in picks}
        return [t for t in self.tools if t.name in chosen]
    # endsnippet

    # --- loop detection -----------------------------------------------

    def record_call(self, name: str, args: dict) -> None:
        """Append a call to the sliding-window history."""
        self._call_history.append(_call_signature(name, args))

    def is_looping(self, name: str, args: dict) -> bool:
        """True if this call would be the `loop_threshold`-th identical
        call within the current window (not yet recorded)."""
        sig = _call_signature(name, args)
        count = sum(1 for s in self._call_history if s == sig)
        return count + 1 >= self.loop_threshold

    def clear_call_history(self) -> None:
        self._call_history.clear()


def query_from_transcript(transcript: Transcript) -> str:
    """Derive a BM25 query from the transcript: first user message plus
    recent assistant activity.

    The first user message is always the anchor — it's the task definition
    we don't want to lose. Recent assistant blocks contribute the current
    direction (text reasoning, most-recent tool calls)."""
    parts: list[str] = []
    if transcript.messages:
        first = transcript.messages[0]
        for b in first.blocks:
            if isinstance(b, TextBlock):
                parts.append(b.text)

    recent_assistant = [
        m for m in transcript.messages[-6:] if m.role == "assistant"
    ]
    for m in recent_assistant:
        for b in m.blocks:
            if isinstance(b, TextBlock):
                parts.append(b.text[:500])
            elif isinstance(b, ToolCall):
                parts.append(f"{b.name} {' '.join(b.args.keys())}")
    return " ".join(parts)


def discovery_tool(catalog: ToolCatalog) -> Tool:
    """Return a `list_available_tools` tool bound to this catalog.

    Pin this tool via `must_include` so the agent can always surface
    capabilities the selector didn't pick this turn.
    """

    @tool_decorator(side_effects={"read"})
    def list_available_tools(filter_term: str | None = None) -> str:
        """List tools available in this harness.

        filter_term: optional substring to match against tool name or
                     description. Use this to narrow a large catalog.

        Returns a newline-separated list of `name — one-line summary`, or
        `(no matching tools)` if the filter matches nothing.

        Use this when you think a capability you need exists but isn't in
        your current tool list. After discovering a tool name, call it
        directly — the catalog will surface it on the next turn.
        """
        results: list[str] = []
        needle = filter_term.lower() if filter_term else None
        for t in catalog.tools:
            first_line = t.description.split("\n", 1)[0].strip()
            text = f"{t.name} — {first_line}"
            if needle is not None and needle not in text.lower():
                continue
            results.append(text)
        return "\n".join(results) if results else "(no matching tools)"

    return list_available_tools
