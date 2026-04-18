"""`_one_turn` — the canonical per-turn helper (Appendix F.1).

Referenced by every `arun` variant from Chapter 5 onward. Opens the
provider stream, forwards events to an optional observer, salvages
partial text for interrupt recovery, and accumulates into a single
`ProviderResponse` for the loop to act on.

Exceptions propagate — `asyncio.CancelledError`, provider errors, and
retry-budget exhaustion all unwind through this function so the caller
decides how to react.
"""

from __future__ import annotations

from typing import Callable

from .messages import Transcript
from .providers.base import (
    Provider,
    ProviderResponse,
    StreamEvent,
    TextDelta,
    accumulate,
)


async def _one_turn(
    provider: Provider,
    transcript: Transcript,
    tool_schemas: list[dict],
    on_event: Callable[[StreamEvent], None] | None = None,
    partial_text: list[str] | None = None,
) -> ProviderResponse:
    """Run one provider turn and return the accumulated response.

    Responsibilities:
      - Open the provider stream.
      - Forward each event to `on_event` if supplied.
      - Capture streaming text into `partial_text` so a caller that
        catches `CancelledError` can salvage what the model had produced.
      - Accumulate into a `ProviderResponse` for the loop to act on.
    """
    stream = provider.astream(transcript, tool_schemas)

    async def forward():
        async for event in stream:
            if on_event is not None:
                on_event(event)
            if partial_text is not None and isinstance(event, TextDelta):
                partial_text.append(event.text)
            yield event

    return await accumulate(forward())
