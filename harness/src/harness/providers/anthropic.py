"""AnthropicProvider: adapter to the official `anthropic` SDK (Ch 3, 4, 10).

Three decisions matter here:

- Assistant turns are replayed exactly as the API returned them. Current
  Claude models verify that thinking blocks belong to the conversation they
  came from, so rebuilding a turn from our own types can be rejected.
- Thinking depth is set with `effort`. Current models reject fixed thinking
  budgets.
- Prompt caching is on by default. An agent loop resends its whole history
  every turn, so it is the largest saving available.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any, Literal

from ..messages import (
    Block,
    Message,
    ReasoningBlock,
    TextBlock,
    ToolCall,
    ToolResult,
    Transcript,
)
from .base import (
    Completed,
    Provider,
    ProviderResponse,
    ReasoningDelta,
    StreamEvent,
    TextDelta,
    ToolCallDelta,
    ToolCallStart,
    accumulate,
)


Effort = Literal["low", "medium", "high", "xhigh", "max"]

# Where a Claude turn keeps its original content blocks for replay.
RAW_CONTENT = "anthropic_content"

_STOP_REASONS = {"stop_sequence": "end_turn", "schema_enforcement_failed": "refusal"}


class AnthropicProvider(Provider):
    """Adapter for Anthropic's Messages API."""

    name: str = "anthropic"

    # snippet: anthropic_adapter
    def __init__(
        self,
        model: str = "claude-sonnet-5-6",
        client: Any | None = None,
        max_output_tokens: int = 16_000,
        effort: Effort | None = None,
        show_thinking: bool = False,
        cache: bool = True,
    ) -> None:
        self.model = model
        self.max_output_tokens = max_output_tokens
        self.effort = effort
        self.show_thinking = show_thinking
        self.cache = cache
        if client is None:
            from anthropic import AsyncAnthropic

            client = AsyncAnthropic()
        self._client = client

    async def astream(
        self, transcript: Transcript, tools: list[dict]
    ) -> AsyncIterator[StreamEvent]:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_output_tokens,
            "messages": [_to_anthropic(m) for m in transcript.messages],
        }
        if tools:
            kwargs["tools"] = tools
        if transcript.system:
            kwargs["system"] = transcript.system
        if self.cache:
            # Caches everything up to the last block, so each turn reads the
            # previous turn's prefix and writes only what is new.
            kwargs["cache_control"] = {"type": "ephemeral"}
        if self.effort is not None:
            kwargs["output_config"] = {"effort": self.effort}
        if self.show_thinking:
            kwargs["thinking"] = {"type": "adaptive", "display": "summarized"}

        current_tool_id: str | None = None
        async with self._client.messages.stream(**kwargs) as stream:
            async for raw in stream:
                event = _translate(raw, current_tool_id)
                if isinstance(event, ToolCallStart):
                    current_tool_id = event.id
                if event is not None:
                    yield event
            final = await stream.get_final_message()

        usage = final.usage
        read = usage.cache_read_input_tokens or 0
        written = usage.cache_creation_input_tokens or 0
        details = getattr(usage, "output_tokens_details", None)
        yield Completed(
            # Anthropic's input_tokens leaves out cached tokens. Ours does not.
            input_tokens=usage.input_tokens + read + written,
            output_tokens=usage.output_tokens,
            reasoning_tokens=getattr(details, "thinking_tokens", 0) or 0,
            reasoning_metadata={RAW_CONTENT: [
                b.model_dump(mode="json", exclude_none=True) for b in final.content
            ]},
            cache_read_tokens=read,
            cache_write_tokens=written,
            stop_reason=_STOP_REASONS.get(
                final.stop_reason or "", final.stop_reason or "end_turn"
            ),
        )
    # endsnippet

    async def acomplete(
        self, transcript: Transcript, tools: list[dict]
    ) -> ProviderResponse:
        return await accumulate(self.astream(transcript, tools))


# ----------------------------------------------------------------------
# Translation between our transcript and Anthropic's wire format.
# ----------------------------------------------------------------------


# snippet: to_anthropic
def _to_anthropic(message: Message) -> dict:
    """Replay Claude's own turns verbatim; rebuild everything else."""
    for block in message.blocks:
        if isinstance(block, ReasoningBlock) and RAW_CONTENT in block.metadata:
            return {"role": message.role, "content": block.metadata[RAW_CONTENT]}
    # Another vendor's reasoning means nothing to Claude, and the API rejects
    # empty text blocks, so both are dropped.
    content = [
        _block_to_anthropic(b) for b in message.blocks
        if not isinstance(b, ReasoningBlock)
        and not (isinstance(b, TextBlock) and not b.text)
    ]
    return {"role": message.role, "content": content or "(no text)"}
# endsnippet


def _block_to_anthropic(block: Block) -> dict:
    match block:
        case TextBlock(text=t):
            return {"type": "text", "text": t}
        case ToolCall(id=i, name=n, args=a):
            return {"type": "tool_use", "id": i, "name": n, "input": a}
        case ToolResult(call_id=i, content=c, is_error=err):
            return {
                "type": "tool_result",
                "tool_use_id": i,
                "content": c,
                "is_error": err,
            }
        case _:
            raise TypeError(f"cannot send {type(block).__name__} to Anthropic")


def _translate(raw: Any, current_tool_id: str | None) -> StreamEvent | None:
    """Convert one raw Anthropic SSE event to a normalized StreamEvent."""
    t = getattr(raw, "type", None)
    if t == "content_block_start":
        block = getattr(raw, "content_block", None)
        if block is not None and getattr(block, "type", None) == "tool_use":
            return ToolCallStart(id=block.id, name=block.name)
        # `thinking` blocks emit their start event but we don't surface it —
        # the text comes through content_block_delta events below.
        return None
    if t == "content_block_delta":
        d = getattr(raw, "delta", None)
        if d is None:
            return None
        d_type = getattr(d, "type", None)
        if d_type == "text_delta":
            return TextDelta(text=d.text)
        if d_type == "thinking_delta":
            return ReasoningDelta(text=d.thinking)
        if d_type == "signature_delta":
            # The signature is attached to the completed thinking block on the
            # final message; we don't need to surface it as a stream event.
            return None
        if d_type == "input_json_delta":
            return ToolCallDelta(
                id=current_tool_id or "",
                args_fragment=d.partial_json,
            )
    return None
