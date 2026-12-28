"""Context reset with a written handoff (Chapter 10).

Compaction shortens a conversation and carries on. A reset ends it: a fresh
agent starts from a handoff note and the artifacts on disk.
"""

from __future__ import annotations

from ..messages import Message, Transcript
from ..providers.base import Provider, ProviderResponse
from .compactor import _render_message_for_summary

HANDOFF_SYSTEM = """\
Write a handoff note for a colleague who continues this work and cannot see
the conversation. Use these headings:

Goal, Done (with evidence), Not done, Decisions and why, Files that matter,
Next step.

State only what the conversation shows. Mark anything unverified as such.
"""


# snippet: handoff
async def handoff(
    provider: Provider, transcript: Transcript
) -> tuple[Transcript, ProviderResponse]:
    """Return a fresh transcript that starts from a handoff note."""
    lines = [line for m in transcript.messages for line in _render_message_for_summary(m)]
    request = Transcript(system=HANDOFF_SYSTEM)
    request.append(Message.user_text("\n".join(lines)))
    response = await provider.acomplete(request, tools=[])
    if not response.text or response.stop_reason != "end_turn":
        raise RuntimeError(f"no usable handoff note ({response.stop_reason})")

    fresh = Transcript(system=transcript.system)
    fresh.append(Message.user_text(f"[handoff from the previous session]\n{response.text}"))
    return fresh, response
# endsnippet
