"""ModelRouter — tiered provider routing (Ch 20).

Picks among `economy`, `mid`, `premium` providers based on the transcript
and an optional `task_hint`. Rule-based — explicit, testable, easy to tune.
Production routers grow toward learned classifiers; this is the honest
starting point.

Token accounting goes through `ContextAccountant.count_tokens(text)` rather
than the `.__dict__.get("text", "")` hack in the Ch 20 sketch. That hack
broke on any message whose blocks weren't simple text (tool calls, tool
results, structured content). The accountant is the right abstraction.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ..context.accountant import ContextAccountant
from ..messages import Message, TextBlock, ToolResult, Transcript
from ..providers.base import Provider


Tier = Literal["economy", "mid", "premium"]


# Token threshold above which long-context preservation matters more than
# cost savings. Empirical — production routers tune this per model family.
LONG_CONTEXT_THRESHOLD = 50_000

# Task hints that map deterministically to a tier.
_ECONOMY_HINTS = frozenset({"classify", "extract", "summarize"})
_PREMIUM_HINTS = frozenset({"code", "plan", "reason"})


@dataclass
class ModelRouter:
    """Choose a provider tier per turn.

    `choose` returns the name of the tier picked — the loop uses that name
    to look up the concrete `Provider`. An overload returns the Provider
    directly for callers that don't care about the label.
    """

    economy: Provider
    mid: Provider
    premium: Provider

    def choose(
        self,
        transcript: Transcript,
        accountant: ContextAccountant | None = None,
        task_hint: str | None = None,
    ) -> str:
        """Return the provider tier name for the next turn.

        Returned strings: "economy", "mid", or "premium". These double as
        Provider attribute names on this router, so
        `getattr(router, router.choose(...))` gets the actual provider.
        """
        tokens = self._approx_transcript_tokens(transcript, accountant)
        if tokens > LONG_CONTEXT_THRESHOLD:
            return "premium"

        if task_hint is not None:
            if task_hint in _ECONOMY_HINTS:
                return "economy"
            if task_hint in _PREMIUM_HINTS:
                return "premium"

        return "mid"

    def provider_for(
        self,
        transcript: Transcript,
        accountant: ContextAccountant | None = None,
        task_hint: str | None = None,
    ) -> Provider:
        """Convenience: return the actual Provider object, not its name."""
        tier = self.choose(transcript, accountant=accountant, task_hint=task_hint)
        return getattr(self, tier)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _approx_transcript_tokens(
        self,
        transcript: Transcript,
        accountant: ContextAccountant | None,
    ) -> int:
        """Count tokens across the transcript + system prompt.

        Uses the provided accountant's `count_tokens` when available; falls
        back to a fresh `ContextAccountant` otherwise. No `__dict__` tricks —
        `TextBlock.text` and `ToolResult.content` are the two text-bearing
        shapes the transcript holds.
        """
        counter = accountant or ContextAccountant()
        total = 0
        if transcript.system:
            total += counter.count_tokens(transcript.system)
        for message in transcript.messages:
            total += _message_tokens(message, counter)
        return total


def _message_tokens(message: Message, counter: ContextAccountant) -> int:
    """Token count for a single message's visible text."""
    total = 0
    for block in message.blocks:
        if isinstance(block, TextBlock):
            total += counter.count_tokens(block.text)
        elif isinstance(block, ToolResult):
            total += counter.count_tokens(block.content)
        # ToolCall blocks contribute arg-JSON size; approximate via repr.
        else:
            total += counter.count_tokens(repr(block))
    return total
