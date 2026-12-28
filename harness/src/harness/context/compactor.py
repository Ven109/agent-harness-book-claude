"""Compactor: summarize old turns, keep the user's words (Chapter 11).

When the context is nearly full, the model summarizes the older turns. Every
message the user wrote stays verbatim, because summaries tend to drop rules
("do not touch the tests") that exist nowhere else.

`mask_first=True` tries placeholders for old tool results before it
summarizes. That is cheaper only without prompt caching, so it is off.

The tool-call log is preserved **structurally**, not just via a prompt
instruction. `Compactor` keeps a `ToolCallLogEntry` sidecar that records
every call/result the compactor has ever seen. When summarization runs, the
log is rendered verbatim into the summarizer's input (so the summary can
reference it) *and* kept on the compactor for the agent to inspect through
`tool_call_log()`. Summarizing away the history can no longer lose the fact
that a side-effecting tool was invoked.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from ..cost.pricing import Usage
from ..messages import (
    Message,
    ReasoningBlock,
    TextBlock,
    ToolCall,
    ToolResult,
    Transcript,
)
from ..providers.base import Provider
from .accountant import ContextAccountant


log = logging.getLogger(__name__)


MASK_TEMPLATE = "[tool_result elided; call_id={call_id}; original_tokens={tokens}]"
MASK_PREFIX = "[tool_result elided"


SUMMARIZER_SYSTEM = """\
You are a conversation summarizer for an AI agent session.

Your job is to condense the provided conversation into a brief summary that
preserves:
- Key facts discovered (files read, values computed, decisions made).
- What was checked, and separately what is only suspected.
- Open questions and in-progress subtasks.
- Which tools have been called and what they returned, in sequence.
- Any user-expressed preferences or constraints.

DO NOT:
- Invent information not present in the transcript.
- Omit tool calls — list each tool call with a one-line outcome.
- Exceed 1000 words.

Return plain prose. The summary replaces the original turns in the agent's
memory, so it must be accurate and complete.
"""


@dataclass(frozen=True)
class ToolCallLogEntry:
    """One entry in the structured tool-call sidecar.

    The compactor records these for every `ToolCall`/`ToolResult` pair it
    sees so that summarization cannot erase the agent's history of what it
    did. `result_preview` is a bounded prefix of the result content —
    enough to disambiguate calls without dragging the full output along.
    """

    call_id: str
    name: str
    args: dict
    is_error: bool
    result_preview: str


@dataclass
class CompactionResult:
    masking_tokens_freed: int = 0
    summarization_turns_replaced: int = 0
    summarization_usage: Usage | None = None
    final_state: str = "green"


def _result_preview(content: str, limit: int = 160) -> str:
    if len(content) <= limit:
        return content
    return content[:limit] + "..."


def mask_older_results(
    transcript: Transcript,
    keep_recent: int,
    accountant: ContextAccountant,
) -> int:
    """Replace tool-result content in all but the most recent `keep_recent`
    results. Idempotent. Returns the number of tokens freed."""
    if keep_recent < 0:
        raise ValueError(f"keep_recent must be >= 0, got {keep_recent}")

    positions: list[tuple[int, int, ToolResult]] = []
    for mi, message in enumerate(transcript.messages):
        for bi, block in enumerate(message.blocks):
            if isinstance(block, ToolResult):
                positions.append((mi, bi, block))

    if len(positions) <= keep_recent:
        return 0

    to_mask = positions if keep_recent == 0 else positions[:-keep_recent]
    freed = 0
    for mi, bi, block in to_mask:
        if block.content.startswith(MASK_PREFIX):
            continue
        original_tokens = accountant.count_tokens(block.content)
        new_content = MASK_TEMPLATE.format(
            call_id=block.call_id, tokens=original_tokens
        )
        new_block = ToolResult(
            call_id=block.call_id,
            content=new_content,
            is_error=block.is_error,
        )
        saved = original_tokens - accountant.count_tokens(new_content)
        if saved <= 0:
            continue  # the placeholder would be longer than the result
        old_message = transcript.messages[mi]
        new_blocks = list(old_message.blocks)
        new_blocks[bi] = new_block
        transcript.messages[mi] = Message(
            role=old_message.role,
            blocks=new_blocks,
            created_at=old_message.created_at,
            id=old_message.id,
        )
        freed += saved
    return freed


SUMMARY_PREFIX = "[session summary"


def _written_by_user(message: Message) -> bool:
    return (
        message.role == "user"
        and any(isinstance(b, TextBlock) for b in message.blocks)
        and not any(isinstance(b, TextBlock) and b.text.startswith(SUMMARY_PREFIX)
                    for b in message.blocks)
    )


def _starts_with_result(message: Message) -> bool:
    return bool(message.blocks) and isinstance(message.blocks[0], ToolResult)


# snippet: drop_reasoning
def drop_reasoning(transcript: Transcript) -> None:
    """Remove reasoning after history was rewritten.

    Providers tie reasoning to the exact conversation it came from. Once an
    earlier turn changes, replaying it is an error, so it goes entirely.
    """
    for message in transcript.messages:
        message.blocks = [
            b for b in message.blocks if not isinstance(b, ReasoningBlock)
        ]
# endsnippet


def _render_message_for_summary(m: Message) -> list[str]:
    parts: list[str] = []
    for block in m.blocks:
        match block:
            case TextBlock(text=t):
                parts.append(f"[{m.role}] {t}")
            case ToolCall(name=n, args=a):
                parts.append(f"[assistant→tool] {n}({a})")
            case ToolResult(content=c, is_error=err):
                prefix = "[tool→error]" if err else "[tool→result]"
                parts.append(f"{prefix} {c}")
    return parts


@dataclass
class Compactor:
    """Orchestrates masking and summarization against the accountant."""

    accountant: ContextAccountant
    provider: Provider
    keep_recent_results: int = 3
    keep_recent_turns_on_summary: int = 6
    mask_first: bool = False
    _tool_call_log: list[ToolCallLogEntry] = field(default_factory=list)
    _logged_call_ids: set[str] = field(default_factory=set)

    def record_transcript(self, transcript: Transcript) -> None:
        """Update the tool-call sidecar with any calls/results not yet seen.

        Call this before compaction so the log captures what the transcript
        still contains; after summarization, the transcript's history is
        gone but the log persists.
        """
        pending_calls: dict[str, ToolCall] = {}
        for message in transcript.messages:
            for block in message.blocks:
                if isinstance(block, ToolCall):
                    pending_calls[block.id] = block
                elif isinstance(block, ToolResult):
                    call = pending_calls.pop(block.call_id, None)
                    if block.call_id in self._logged_call_ids:
                        continue
                    if block.content.startswith(MASK_PREFIX):
                        # don't overwrite with a mask placeholder
                        continue
                    entry = ToolCallLogEntry(
                        call_id=block.call_id,
                        name=call.name if call is not None else "(unknown)",
                        args=dict(call.args) if call is not None else {},
                        is_error=block.is_error,
                        result_preview=_result_preview(block.content),
                    )
                    self._tool_call_log.append(entry)
                    self._logged_call_ids.add(block.call_id)

    def tool_call_log(self) -> list[ToolCallLogEntry]:
        """Return the structured tool-call log (for inspection/auditing)."""
        return list(self._tool_call_log)

    async def compact_if_needed(
        self,
        transcript: Transcript,
        tools: list[dict],
    ) -> CompactionResult:
        self.record_transcript(transcript)
        result = CompactionResult()

        snap = self.accountant.snapshot(transcript, tools=tools)
        result.final_state = snap.state
        if snap.state != "red":
            return result

        freed = mask_older_results(
            transcript, self.keep_recent_results, self.accountant
        ) if self.mask_first else 0
        result.masking_tokens_freed = freed
        if freed:
            drop_reasoning(transcript)
        snap = self.accountant.snapshot(transcript, tools=tools)
        result.final_state = snap.state
        if snap.state != "red":
            return result

        summary = await self._summarize_prefix(transcript)
        if summary is not None:
            turns_replaced, usage = summary
            result.summarization_turns_replaced = turns_replaced
            result.summarization_usage = usage
            drop_reasoning(transcript)

        snap = self.accountant.snapshot(transcript, tools=tools)
        result.final_state = snap.state
        if snap.state == "red":
            log.warning(
                "compaction could not bring transcript under red threshold "
                "(state=%s, utilization=%.2f)",
                snap.state, snap.utilization,
            )
        return result

    async def _summarize_prefix(
        self,
        transcript: Transcript,
    ) -> tuple[int, Usage] | None:
        """Replace the mid-transcript prefix with a single synthetic summary.

        Preserves everything the user wrote, and the last
        `keep_recent_turns_on_summary` messages. Returns
        (turns_replaced, usage), or None if there isn't enough prefix to
        summarize.
        """
        if len(transcript.messages) <= self.keep_recent_turns_on_summary + 1:
            return None

        prefix_end = len(transcript.messages) - self.keep_recent_turns_on_summary
        # Never cut between a tool call and its results: a result whose call
        # was summarized away makes the next request invalid.
        while prefix_end > 1 and _starts_with_result(transcript.messages[prefix_end]):
            prefix_end -= 1
        prefix_to_summarize = transcript.messages[1:prefix_end]
        if all(_written_by_user(m) for m in prefix_to_summarize):
            return None  # nothing here may be shortened

        rendered_parts: list[str] = []
        for m in prefix_to_summarize:
            rendered_parts.extend(_render_message_for_summary(m))
        rendered = "\n".join(rendered_parts)

        log_lines = [
            f"- {e.name}({e.args}) → {'ERROR ' if e.is_error else ''}"
            f"{e.result_preview}"
            for e in self._tool_call_log
        ]
        tool_log_block = (
            "\n\nKnown tool-call history (authoritative, preserve in summary):\n"
            + "\n".join(log_lines)
            if log_lines else ""
        )

        sub_transcript = Transcript(system=SUMMARIZER_SYSTEM)
        sub_transcript.append(Message.user_text(
            f"Summarize this conversation.\n\n{rendered}{tool_log_block}"
        ))

        response = await self.provider.acomplete(sub_transcript, tools=[])
        if not response.text or response.stop_reason != "end_turn":
            # Replacing real history with a missing or cut-off summary is worse
            # than staying over the threshold. Keep the history.
            log.warning("summary unusable (stop_reason=%s)", response.stop_reason)
            return 0, response.usage
        summary_text = response.text

        # snippet: keep_user_messages
        # Rules often exist only in what the user typed. Keep that word for word.
        from_user = [m for m in prefix_to_summarize if _written_by_user(m)]
        summary_message = Message.user_text(
            f"{SUMMARY_PREFIX}, {len(prefix_to_summarize)} messages replaced]\n"
            f"{summary_text}"
        )
        transcript.messages[1:prefix_end] = [*from_user, summary_message]
        # endsnippet

        return len(prefix_to_summarize), response.usage
