"""MockProvider — the scripted provider used in Chapter 2 and in tests.

Walks through a fixed list of `ProviderResponse` values, one per call.
The streaming path fabricates a minimal event sequence from each scripted
response so the mock plugs into the same `astream`/`acomplete` protocol
every real adapter implements.
"""

from __future__ import annotations

from typing import AsyncIterator

from ..messages import Transcript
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


class MockProvider(Provider):
    """A scripted provider for teaching and testing."""

    name: str = "mock"
    model: str = "mock"
    max_output_tokens: int = 1000

    def __init__(self, responses: list[ProviderResponse]) -> None:
        self._responses = list(responses)
        self._index = 0

    def _next_response(self) -> ProviderResponse:
        if self._index >= len(self._responses):
            raise RuntimeError("mock ran out of responses")
        response = self._responses[self._index]
        self._index += 1
        return response

    async def astream(
        self, transcript: Transcript, tools: list[dict]
    ) -> AsyncIterator[StreamEvent]:
        response = self._next_response()

        # Reasoning (if scripted) streams first, then the text or tool calls.
        if response.reasoning_text:
            yield ReasoningDelta(text=response.reasoning_text)

        if response.text:
            yield TextDelta(text=response.text)

        if response.is_tool_call:
            import json

            # Emit every scripted tool call as start+delta — exercises
            # accumulate's batched-dispatch path even for one call.
            for ref in response.tool_calls:
                yield ToolCallStart(id=ref.id, name=ref.name)
                yield ToolCallDelta(
                    id=ref.id,
                    args_fragment=json.dumps(ref.args),
                )

        yield Completed(
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            reasoning_tokens=response.reasoning_tokens,
            reasoning_metadata=response.reasoning_metadata,
            cache_read_tokens=response.cache_read_tokens,
            cache_write_tokens=response.cache_write_tokens,
            stop_reason=response.stop_reason,
        )

    async def acomplete(
        self, transcript: Transcript, tools: list[dict]
    ) -> ProviderResponse:
        return await accumulate(self.astream(transcript, tools))
