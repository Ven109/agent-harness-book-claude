"""OpenAIProvider — adapter to the OpenAI Responses API (Ch 3, Ch 5).

Uses `/v1/responses` rather than `/v1/chat/completions`:

- OpenAI recommends Responses as the agentic surface for new work.
- vLLM and Ollama both ship Responses support; the same code runs against
  a local server via `LocalProvider` without changes.
- Tool calls and tool results are first-class typed input items, which
  maps cleanly to our internal `ToolCall` / `ToolResult` block types.

Ch 3 shows a sync `complete()` against Responses; Ch 5 promotes the
adapter to streaming via `astream` + `acomplete`.
"""

from __future__ import annotations

import json
from typing import Any, AsyncIterator

from typing import Literal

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


ReasoningEffort = Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"]


class OpenAIProvider(Provider):
    """Adapter for OpenAI's Responses API with streaming."""

    name: str = "openai"

    def __init__(
        self,
        model: str = "gpt-6.2-sol",
        client: Any | None = None,
        max_output_tokens: int = 16_000,
        reasoning_effort: ReasoningEffort | None = None,
    ) -> None:
        self.model = model
        self.max_output_tokens = max_output_tokens
        self.reasoning_effort = reasoning_effort
        if client is None:
            # Import the specific symbol (not `import openai`) so there's no
            # ambiguity with this module's own name, `harness.providers.openai`.
            from openai import AsyncOpenAI  # external SDK

            client = AsyncOpenAI()
        self._client = client

    # ------------------------------------------------------------------
    # Streaming.
    # ------------------------------------------------------------------

    async def astream(
        self, transcript: Transcript, tools: list[dict]
    ) -> AsyncIterator[StreamEvent]:
        input_items: list[dict] = []
        for m in transcript.messages:
            input_items.extend(_to_responses_input(m))

        responses_tools = [_tool_to_responses(t) for t in tools] if tools else None

        kwargs: dict[str, Any] = {
            "model": self.model,
            "input": input_items,
            "max_output_tokens": self.max_output_tokens,
            "stream": True,
        }
        if transcript.system:
            kwargs["instructions"] = transcript.system
        if responses_tools:
            kwargs["tools"] = responses_tools
            # Parallel tool calls are enabled (Responses default). The
            # accumulator and loop both handle batches natively — see
            # note in anthropic.py.
        if self.reasoning_effort is not None:
            kwargs["reasoning"] = {"effort": self.reasoning_effort}
            # Ask Responses for the encrypted reasoning so we can replay it
            # across turns without relying on `previous_response_id`. The
            # content is opaque to us; we just round-trip the blob.
            kwargs["include"] = ["reasoning.encrypted_content"]
            kwargs["store"] = False  # we manage state locally

        stream = await self._client.responses.create(**kwargs)

        # Map streaming function_call item_ids → call_ids, since the
        # argument-delta events reference the item_id but tools dispatch
        # by call_id.
        call_ids_by_item: dict[str, str] = {}

        # Accumulate reasoning item metadata so we can round-trip it.
        # Keyed by the reasoning item's `id`; the encrypted blob arrives
        # on response.output_item.done (or on response.completed via
        # response.output).
        reasoning_item_meta: dict[str, dict] = {}

        input_tokens = 0
        output_tokens = 0
        reasoning_tokens = 0
        cached_tokens = 0
        stop_reason = "end_turn"

        async for event in stream:
            et = getattr(event, "type", None)

            # Assistant text streaming.
            if et == "response.output_text.delta":
                delta = getattr(event, "delta", "") or ""
                if delta:
                    yield TextDelta(text=delta)
                continue

            # Reasoning summary streaming — Responses emits these when
            # `reasoning.effort` is set and the model exposes a summary.
            if et in (
                "response.reasoning_summary_text.delta",
                "response.reasoning.delta",  # forward-compat for alternate names
            ):
                delta = getattr(event, "delta", "") or ""
                if delta:
                    yield ReasoningDelta(text=delta)
                continue

            # A new output item started. function_call items get ToolCallStart;
            # reasoning items we just record (their text arrives via the
            # delta events above).
            if et == "response.output_item.added":
                item = getattr(event, "item", None)
                if item is None:
                    continue
                item_type = getattr(item, "type", None)
                if item_type == "function_call":
                    call_id = getattr(item, "call_id", None) or getattr(item, "id", "")
                    item_id = getattr(item, "id", "") or call_id
                    name = getattr(item, "name", "") or ""
                    if item_id:
                        call_ids_by_item[item_id] = call_id
                    yield ToolCallStart(id=call_id, name=name)
                elif item_type == "reasoning":
                    rid = getattr(item, "id", "") or ""
                    if rid:
                        reasoning_item_meta.setdefault(rid, {"id": rid})
                continue

            # The reasoning item finished — capture its encrypted_content
            # so we can replay it on the next turn.
            if et == "response.output_item.done":
                item = getattr(event, "item", None)
                if item is None or getattr(item, "type", None) != "reasoning":
                    continue
                rid = getattr(item, "id", "") or ""
                enc = getattr(item, "encrypted_content", None)
                if rid:
                    reasoning_item_meta.setdefault(rid, {"id": rid})
                    if enc:
                        reasoning_item_meta[rid]["encrypted_content"] = enc
                continue

            # Function-call arguments stream as delta fragments.
            if et == "response.function_call_arguments.delta":
                delta = getattr(event, "delta", "") or ""
                if not delta:
                    continue
                item_id = getattr(event, "item_id", "") or ""
                call_id = call_ids_by_item.get(item_id, item_id)
                yield ToolCallDelta(id=call_id, args_fragment=delta)
                continue

            # Final event carries usage.
            if et in ("response.failed", "error"):
                failed = getattr(event, "response", None)
                detail = getattr(failed, "error", None) or getattr(event, "message", "")
                raise RuntimeError(f"OpenAI response failed: {detail}")

            if et in ("response.completed", "response.incomplete"):
                response = getattr(event, "response", None)
                if et == "response.incomplete":
                    details = getattr(response, "incomplete_details", None)
                    why = getattr(details, "reason", None)
                    stop_reason = (
                        "refusal" if why == "content_filter" else "max_tokens"
                    )
                usage = getattr(response, "usage", None) if response else None
                if usage is not None:
                    input_tokens = getattr(usage, "input_tokens", 0) or 0
                    output_tokens = getattr(usage, "output_tokens", 0) or 0
                    in_details = getattr(usage, "input_tokens_details", None)
                    cached_tokens = getattr(in_details, "cached_tokens", 0) or 0
                    # Responses breaks reasoning tokens out on
                    # usage.output_tokens_details.reasoning_tokens; it's a
                    # subset of output_tokens, not additive.
                    details = getattr(usage, "output_tokens_details", None)
                    if details is not None:
                        reasoning_tokens = (
                            getattr(details, "reasoning_tokens", 0) or 0
                        )
                continue

        # Flatten the reasoning metadata. If multiple reasoning items were
        # emitted in one turn (rare but possible) we keep them in an ordered
        # list; the translator below emits one input item per entry.
        reasoning_payload: dict = {}
        if reasoning_item_meta:
            reasoning_payload = {
                "openai_items": list(reasoning_item_meta.values()),
            }

        yield Completed(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            reasoning_tokens=reasoning_tokens,
            reasoning_metadata=reasoning_payload,
            cache_read_tokens=cached_tokens,
            stop_reason=stop_reason,
        )

    async def acomplete(
        self, transcript: Transcript, tools: list[dict]
    ) -> ProviderResponse:
        return await accumulate(self.astream(transcript, tools))

    async def complete(
        self, transcript: Transcript, tools: list[dict]
    ) -> ProviderResponse:
        return await self.acomplete(transcript, tools)


# ----------------------------------------------------------------------
# Translation — internal transcript ↔ OpenAI Responses input shape.
# ----------------------------------------------------------------------


def _tool_to_responses(tool: dict) -> dict:
    """Our canonical tool schema → Responses function-tool shape.

    Our shape matches Anthropic's: ``{name, description, input_schema}``.
    Responses flattens the function: ``{type, name, description, parameters}``.
    """
    return {
        "type": "function",
        "name": tool["name"],
        "description": tool.get("description", ""),
        "parameters": tool.get("input_schema", tool.get("parameters", {})),
    }


def _to_responses_input(message: Message) -> list[dict]:
    """Expand one internal message into one-or-more Responses input items.

    Responses input is a heterogeneous list of typed items:
    role-tagged `{role, content}` entries, `function_call` items,
    `function_call_output` items, and (with stateless replay)
    `reasoning` items. A single `Message` with multiple tool-call blocks
    expands to multiple function_call items.

    Reasoning replay: if a `ReasoningBlock` carries an
    `openai_items` list in its metadata (we stashed id +
    encrypted_content on the way in), we emit reasoning input items so
    the model sees its prior chain-of-thought. This is the stateless
    equivalent of threading `previous_response_id`. When there's no
    metadata — say, a `ReasoningBlock` came from Anthropic, or the
    provider wasn't configured with `include=["reasoning.encrypted_content"]`
    — we skip it, because the Responses API won't accept a raw text
    reasoning item.
    """
    tool_results = [b for b in message.blocks if isinstance(b, ToolResult)]
    if tool_results:
        return [
            {
                "type": "function_call_output",
                "call_id": b.call_id,
                "output": b.content,
            }
            for b in tool_results
        ]

    items: list[dict] = []

    # Reasoning items first — they precede the tool call or assistant
    # message in the Responses output, and must keep that order on input.
    reasoning_blocks = [b for b in message.blocks if isinstance(b, ReasoningBlock)]
    for rb in reasoning_blocks:
        for spec in rb.metadata.get("openai_items") or []:
            item: dict[str, Any] = {"type": "reasoning"}
            if rid := spec.get("id"):
                item["id"] = rid
            if enc := spec.get("encrypted_content"):
                item["encrypted_content"] = enc
            # `summary` is required by the schema — empty list is fine.
            item["summary"] = spec.get("summary") or []
            items.append(item)

    tool_calls = [b for b in message.blocks if isinstance(b, ToolCall)]
    text_blocks = [b for b in message.blocks if isinstance(b, TextBlock)]
    if tool_calls:
        if text_blocks:
            text = "\n".join(b.text for b in text_blocks)
            if text:
                items.append({"role": "assistant", "content": text})
        for b in tool_calls:
            items.append({
                "type": "function_call",
                "call_id": b.id,
                "name": b.name,
                "arguments": json.dumps(b.args),
            })
        return items

    text = "\n".join(b.text for b in text_blocks)
    items.append({"role": message.role, "content": text})
    return items


def _block_to_openai(block: Block) -> dict:
    """Render a single block in Responses input shape — for tests/debugging."""
    match block:
        case TextBlock(text=t):
            return {"type": "text", "text": t}
        case ToolCall(id=i, name=n, args=a):
            return {
                "type": "function_call",
                "call_id": i,
                "name": n,
                "arguments": json.dumps(a),
            }
        case ToolResult(call_id=i, content=c):
            return {"type": "function_call_output", "call_id": i, "output": c}
        case ReasoningBlock(metadata=meta):
            return {"type": "reasoning", "items": meta.get("openai_items") or []}
