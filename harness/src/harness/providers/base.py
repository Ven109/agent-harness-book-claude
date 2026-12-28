"""Provider protocol, ProviderResponse, StreamEvent, `accumulate`.

Introduced in Chapter 2 (sync complete) and promoted to async
astream/acomplete in Chapter 5. `accumulate` consumes a stream of
StreamEvents and returns a single ProviderResponse — used by the
canonical `_one_turn` in Appendix F.1.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import AsyncIterator, Literal, Protocol, runtime_checkable

from ..cost.pricing import Usage
from ..messages import Transcript


# ----------------------------------------------------------------------
# Streaming events (Chapter 5). Normalized across providers so the loop
# never sees vendor-specific event shapes.
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class TextDelta:
    text: str
    kind: Literal["text_delta"] = "text_delta"


@dataclass(frozen=True)
class ReasoningDelta:
    """A fragment of model-internal reasoning ("thinking" / "reasoning").

    Emitted by reasoning-capable providers when extended thinking is on
    (Anthropic) or `reasoning.effort` is set (OpenAI Responses). The loop
    can show these to the user or log them for observability, but they are
    not part of the final answer.
    """

    text: str
    kind: Literal["reasoning_delta"] = "reasoning_delta"


@dataclass(frozen=True)
class ToolCallStart:
    id: str
    name: str
    kind: Literal["tool_call_start"] = "tool_call_start"


@dataclass(frozen=True)
class ToolCallDelta:
    id: str
    args_fragment: str  # partial JSON, concatenated across deltas
    kind: Literal["tool_call_delta"] = "tool_call_delta"


@dataclass(frozen=True)
class Completed:
    input_tokens: int
    output_tokens: int
    reasoning_tokens: int = 0  # subset of output_tokens, broken out for accounting
    reasoning_metadata: dict = field(default_factory=dict)  # provider-specific
    cache_read_tokens: int = 0   # subset of input_tokens
    cache_write_tokens: int = 0  # subset of input_tokens
    stop_reason: str = "end_turn"  # normalized; see ProviderResponse
    kind: Literal["completed"] = "completed"


StreamEvent = TextDelta | ReasoningDelta | ToolCallStart | ToolCallDelta | Completed


# ----------------------------------------------------------------------
# ProviderResponse — one turn's worth of information the loop needs.
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class ToolCallRef:
    """One tool invocation in a `ProviderResponse`.

    This is the pre-transcript handoff shape: what the provider asked for
    this turn. The in-transcript equivalent is ``messages.ToolCall`` (a
    content block with a ``kind`` discriminator). The loop constructs one
    in-transcript ``ToolCall`` from each ``ToolCallRef`` when it commits
    the assistant message.
    """

    id: str
    name: str
    args: dict


@dataclass(frozen=True)
class ProviderResponse:
    """A provider's response to one complete() call.

    ``tool_calls`` is empty for a final answer. A tool-call turn may also
    carry ``text``: models often say what they are about to do. Providers
    routinely batch multiple tool calls in a single response (OpenAI
    Responses, Anthropic Messages, and many OpenAI-compatible local servers
    that don't honor ``parallel_tool_calls=False``). The tuple preserves
    arrival order; the loop dispatches each call sequentially.

    ``reasoning_text`` is optional and orthogonal: a reasoning trace may
    accompany either a text answer or a tool-call batch. Token counts come
    from the provider's own accounting where available; ``reasoning_tokens``
    is a subset of ``output_tokens`` broken out for cost attribution.

    ``input_tokens`` is the whole prompt, cached or not. The two cache counts
    are subsets of it. ``stop_reason`` is normalized to ``end_turn``,
    ``tool_use``, ``max_tokens`` or ``refusal``; anything else passes through.
    """

    text: str | None = None
    tool_calls: tuple[ToolCallRef, ...] = ()
    reasoning_text: str | None = None
    reasoning_metadata: dict = field(default_factory=dict)  # provider-specific
    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    stop_reason: str = "end_turn"

    @property
    def usage(self) -> Usage:
        return Usage(
            self.input_tokens, self.output_tokens,
            self.cache_read_tokens, self.cache_write_tokens,
        )

    @property
    def is_tool_call(self) -> bool:
        return len(self.tool_calls) > 0

    @property
    def is_final(self) -> bool:
        return self.text is not None and not self.tool_calls

    # --- Back-compat shortcuts into tool_calls[0] -------------------
    # Before we supported batched calls, ProviderResponse exposed
    # singular fields. These shortcuts let existing code that reads
    # `response.tool_name` / `.tool_args` / `.tool_call_id` keep working
    # in the common single-call case; migrate to iterating `.tool_calls`
    # for the parallel case.

    @property
    def tool_call_id(self) -> str | None:
        return self.tool_calls[0].id if self.tool_calls else None

    @property
    def tool_name(self) -> str | None:
        return self.tool_calls[0].name if self.tool_calls else None

    @property
    def tool_args(self) -> dict | None:
        return self.tool_calls[0].args if self.tool_calls else None


# ----------------------------------------------------------------------
# Provider protocol. Every adapter implements this.
# ----------------------------------------------------------------------


@runtime_checkable
class Provider(Protocol):
    """Adapter surface every provider implements.

    `astream` is the primary method — `acomplete` is a convenience
    wrapper for callers that don't care about streaming.
    """

    name: str

    def astream(
        self, transcript: Transcript, tools: list[dict]
    ) -> AsyncIterator[StreamEvent]:
        ...

    async def acomplete(
        self, transcript: Transcript, tools: list[dict]
    ) -> ProviderResponse:
        ...


# ----------------------------------------------------------------------
# accumulate — drain a StreamEvent iterator into a ProviderResponse.
# ----------------------------------------------------------------------


async def accumulate(stream: AsyncIterator[StreamEvent]) -> ProviderResponse:
    """Consume a stream of StreamEvents and produce one ProviderResponse.

    Handles parallel tool calls cleanly: every `ToolCallStart` opens a new
    entry keyed by id, every `ToolCallDelta` appends to the entry keyed by
    the same id (falling back to the last-opened entry if the delta omits
    its id, and creating a synthetic `_orphan_N` entry if a fragment
    arrives before any Start — defensive, never silently drops data). At
    the close, each entry's argument buffer is parsed as JSON and emitted
    as a `ToolCallRef` in arrival order.
    """
    text_parts: list[str] = []
    reasoning_parts: list[str] = []

    # Keyed by tool id, values are {"name": str, "args_buffer": str}.
    tool_entries: dict[str, dict] = {}
    # Arrival order of ids (dict ordering is insertion-stable but we also
    # remember this explicitly so fallback/orphan cases stay ordered).
    tool_ids_in_order: list[str] = []
    last_opened_id: str | None = None
    orphan_counter = 0

    completed = Completed(0, 0)

    async for event in stream:
        match event:
            case TextDelta(text=t):
                text_parts.append(t)
            case ReasoningDelta(text=t):
                reasoning_parts.append(t)
            case ToolCallStart(id=i, name=n):
                entry_id = i or f"_orphan_{orphan_counter}"
                if not i:
                    orphan_counter += 1
                if entry_id not in tool_entries:
                    tool_entries[entry_id] = {"name": n, "args_buffer": ""}
                    tool_ids_in_order.append(entry_id)
                else:
                    # Duplicate start for the same id — update name, keep buffer.
                    tool_entries[entry_id]["name"] = n
                last_opened_id = entry_id
            case ToolCallDelta(id=i, args_fragment=frag):
                # Fragments reference their parent tool_id. Fall back to the
                # last-opened entry if the delta omits an id (some providers
                # stream args-deltas without repeating the id). Synthesize an
                # orphan entry as a last resort rather than drop the fragment.
                target_id = i or last_opened_id
                if target_id is None:
                    target_id = f"_orphan_{orphan_counter}"
                    orphan_counter += 1
                    tool_entries[target_id] = {"name": "", "args_buffer": ""}
                    tool_ids_in_order.append(target_id)
                    last_opened_id = target_id
                elif target_id not in tool_entries:
                    tool_entries[target_id] = {"name": "", "args_buffer": ""}
                    tool_ids_in_order.append(target_id)
                    last_opened_id = target_id
                tool_entries[target_id]["args_buffer"] += frag
            case Completed():
                completed = event

    reasoning_text = "".join(reasoning_parts) if reasoning_parts else None

    tool_calls: list[ToolCallRef] = []
    for tid in tool_ids_in_order:
        entry = tool_entries[tid]
        try:
            args = json.loads(entry["args_buffer"]) if entry["args_buffer"] else {}
        except json.JSONDecodeError:
            # Surface the raw buffer so the registry's validator can report
            # a structured error back to the model on the next turn.
            args = {"_raw": entry["args_buffer"]}
        tool_calls.append(ToolCallRef(id=tid, name=entry["name"], args=args))

    text = "".join(text_parts)
    return ProviderResponse(
        text=text if text or not tool_calls else None,
        tool_calls=tuple(tool_calls),
        reasoning_text=reasoning_text,
        reasoning_metadata=dict(completed.reasoning_metadata),
        input_tokens=completed.input_tokens,
        output_tokens=completed.output_tokens,
        reasoning_tokens=completed.reasoning_tokens,
        cache_read_tokens=completed.cache_read_tokens,
        cache_write_tokens=completed.cache_write_tokens,
        stop_reason=completed.stop_reason,
    )
