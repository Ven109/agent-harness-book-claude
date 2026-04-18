"""AnthropicProvider — adapter to the official `anthropic` SDK (Ch 3, Ch 5).

- Ch 3 defines the sync `complete` shape and the internal-to-Anthropic
  message translation helpers.
- Ch 5 promotes the provider to an async streaming adapter implementing
  the `astream` / `acomplete` protocol.
- Extended thinking (Anthropic's name for reasoning) is enabled via
  ``enable_thinking=True`` + ``thinking_budget_tokens``. When enabled,
  ``ReasoningBlock`` blocks are preserved in the transcript on subsequent
  turns — Anthropic requires this when thinking is combined with tools.
"""

from __future__ import annotations

from typing import Any, AsyncIterator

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


class AnthropicProvider(Provider):
    """Adapter for Anthropic's Messages API with streaming + extended thinking."""

    name: str = "anthropic"

    def __init__(
        self,
        model: str = "claude-sonnet-4-6",
        client: Any | None = None,
        max_tokens: int = 4096,
        enable_thinking: bool = False,
        thinking_budget_tokens: int = 2000,
    ) -> None:
        self.model = model
        self.max_tokens = max_tokens
        self.enable_thinking = enable_thinking
        self.thinking_budget_tokens = thinking_budget_tokens
        if enable_thinking and max_tokens <= thinking_budget_tokens:
            # max_tokens is the cap across thinking + answer. Leave headroom
            # for the final answer, otherwise the API rejects the request.
            raise ValueError(
                f"max_tokens ({max_tokens}) must exceed "
                f"thinking_budget_tokens ({thinking_budget_tokens})"
            )
        if client is None:
            # Import the specific symbol (not `import anthropic`) so there's no
            # ambiguity with this module's own name, `harness.providers.anthropic`.
            from anthropic import AsyncAnthropic  # external SDK

            client = AsyncAnthropic()
        self._client = client

    # ------------------------------------------------------------------
    # Streaming entry point (Ch 5).
    # ------------------------------------------------------------------

    async def astream(
        self, transcript: Transcript, tools: list[dict]
    ) -> AsyncIterator[StreamEvent]:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": [_to_anthropic(m, self.enable_thinking)
                          for m in transcript.messages],
            "tools": tools,
        }
        if transcript.system:
            kwargs["system"] = transcript.system
        if self.enable_thinking:
            kwargs["thinking"] = {
                "type": "enabled",
                "budget_tokens": self.thinking_budget_tokens,
            }
        # Parallel tool use is Anthropic's default and we handle it natively:
        # `accumulate` collects every tool_use into a ToolCallRef, the loop
        # dispatches them sequentially in arrival order, one tool_result
        # message per call. Letting the model batch saves turns on tasks
        # that naturally want several reads at once.

        current_tool_id: str | None = None
        async with self._client.messages.stream(**kwargs) as stream:
            async for raw in stream:
                event = _translate(raw, current_tool_id)
                if isinstance(event, ToolCallStart):
                    current_tool_id = event.id
                if event is not None:
                    yield event

            final = await stream.get_final_message()
            # Anthropic reports thinking tokens under `cache_creation_input_tokens`
            # historically; newer API exposes them in `usage.output_tokens` already.
            # We use output_tokens as the canonical total and leave reasoning_tokens
            # at 0 unless the SDK surfaces a specific field.
            reasoning_tokens = int(
                getattr(final.usage, "cache_creation_input_tokens", 0) or 0
            )
            yield Completed(
                input_tokens=final.usage.input_tokens,
                output_tokens=final.usage.output_tokens,
                reasoning_tokens=reasoning_tokens,
            )

    async def acomplete(
        self, transcript: Transcript, tools: list[dict]
    ) -> ProviderResponse:
        return await accumulate(self.astream(transcript, tools))

    # ------------------------------------------------------------------
    # Non-streaming convenience — retained for scripts and tests that
    # don't need streaming and want to hit the sync SDK surface.
    # ------------------------------------------------------------------

    async def complete(
        self, transcript: Transcript, tools: list[dict]
    ) -> ProviderResponse:
        return await self.acomplete(transcript, tools)


# ----------------------------------------------------------------------
# Translation — internal transcript ↔ Anthropic wire format.
# ----------------------------------------------------------------------


def _to_anthropic(message: Message, keep_reasoning: bool) -> dict:
    content: list[dict] = []
    for block in message.blocks:
        if isinstance(block, ReasoningBlock) and not keep_reasoning:
            # Drop reasoning when thinking isn't enabled for the next turn —
            # the API rejects a `thinking` block without the extended-thinking
            # feature active. With `keep_reasoning=True`, the signature in
            # `metadata["signature"]` is required for the API to accept it.
            continue
        content.append(_block_to_anthropic(block))
    return {"role": message.role, "content": content}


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
        case ReasoningBlock(text=t, metadata=meta):
            # Anthropic requires both the thinking text AND the opaque
            # `signature` field on round-trip. The signature is stored
            # in metadata when the block was first emitted.
            out: dict[str, Any] = {"type": "thinking", "thinking": t}
            signature = meta.get("signature")
            if signature:
                out["signature"] = signature
            return out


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
