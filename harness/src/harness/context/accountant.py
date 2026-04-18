"""ContextAccountant — per-component token budget and snapshots (Chapter 7).

The accountant is pure measurement. Given a transcript, the tool schemas
currently exposed, and any retrieved context, it produces a snapshot with
per-component token counts and a traffic-light state (green / yellow /
red). Chapter 8's compactor consumes snapshots to decide when to act.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Literal

import tiktoken

from ..messages import (
    Block,
    Message,
    ReasoningBlock,
    TextBlock,
    ToolCall,
    ToolResult,
    Transcript,
)


Component = Literal["system", "tools", "history", "retrieved", "headroom"]


# Per-message framing overhead most providers charge for the envelope.
_MESSAGE_OVERHEAD_TOKENS = 4
# Approximate framing for a tool_use block beyond its payload.
_TOOL_CALL_OVERHEAD_TOKENS = 6
# Approximate framing for a tool_result block beyond its content.
_TOOL_RESULT_OVERHEAD_TOKENS = 4


@dataclass
class ContextBudget:
    window_size: int = 200_000
    headroom: int = 4096  # reserved for the model's response
    yellow_threshold: float = 0.60
    red_threshold: float = 0.80

    @property
    def usable(self) -> int:
        return max(1, self.window_size - self.headroom)


@dataclass
class ContextSnapshot:
    totals: dict[Component, int] = field(default_factory=dict)
    budget: ContextBudget = field(default_factory=ContextBudget)

    @property
    def total_used(self) -> int:
        return sum(v for k, v in self.totals.items() if k != "headroom")

    @property
    def utilization(self) -> float:
        return self.total_used / self.budget.usable

    @property
    def state(self) -> Literal["green", "yellow", "red"]:
        u = self.utilization
        if u >= self.budget.red_threshold:
            return "red"
        if u >= self.budget.yellow_threshold:
            return "yellow"
        return "green"


class ContextAccountant:
    """Counts tokens per component across a transcript."""

    def __init__(
        self,
        encoding_name: str = "cl100k_base",
        budget: ContextBudget | None = None,
    ) -> None:
        self._encoding_name = encoding_name
        self._encoding = tiktoken.get_encoding(encoding_name)
        self.budget = budget or ContextBudget()

    # ------------------------------------------------------------------
    # Public token counter — used by compactors, selectors, and tests.
    # ------------------------------------------------------------------

    def count_tokens(self, s: str) -> int:
        """Count tokens in a string with the accountant's encoding."""
        if not s:
            return 0
        return len(self._encoding.encode(s))

    # ------------------------------------------------------------------
    # Snapshot of current context usage.
    # ------------------------------------------------------------------

    def snapshot(
        self,
        transcript: Transcript,
        tools: list[dict] | None = None,
        retrieved: list[str] | None = None,
    ) -> ContextSnapshot:
        totals: dict[Component, int] = {
            "system": self.count_tokens(transcript.system or ""),
            "tools": sum(
                self.count_tokens(json.dumps(t)) for t in (tools or [])
            ),
            "history": sum(self._count_message(m) for m in transcript.messages),
            "retrieved": sum(self.count_tokens(r) for r in (retrieved or [])),
            "headroom": self.budget.headroom,
        }
        return ContextSnapshot(totals=totals, budget=self.budget)

    # ------------------------------------------------------------------
    # Internal counters.
    # ------------------------------------------------------------------

    def _count_message(self, m: Message) -> int:
        total = _MESSAGE_OVERHEAD_TOKENS
        for block in m.blocks:
            total += self._count_block(block)
        return total

    def _count_block(self, block: Block) -> int:
        match block:
            case TextBlock(text=t):
                return self.count_tokens(t)
            case ToolCall(name=n, args=a):
                return (
                    self.count_tokens(n)
                    + self.count_tokens(json.dumps(a))
                    + _TOOL_CALL_OVERHEAD_TOKENS
                )
            case ToolResult(content=c):
                return self.count_tokens(c) + _TOOL_RESULT_OVERHEAD_TOKENS
            case ReasoningBlock(text=t):
                # Reasoning blocks count against history only when the adapter
                # preserves them across turns (Anthropic with thinking+tools).
                # The token weight is the text itself — signatures are opaque
                # and negligible.
                return self.count_tokens(t)
