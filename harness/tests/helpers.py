"""Small builders shared by the tests."""
from harness.providers.base import ProviderResponse, ToolCallRef
from harness.providers.mock import MockProvider


def answer(text="done", **kw):
    return ProviderResponse(text=text, input_tokens=100, output_tokens=10, **kw)


def calls(*specs, text=None, stop_reason="tool_use", **kw):
    refs = tuple(ToolCallRef(id=i, name=n, args=a) for i, n, a in specs)
    return ProviderResponse(text=text, tool_calls=refs, stop_reason=stop_reason,
                            input_tokens=100, output_tokens=10, **kw)


class PaidMock(MockProvider):
    """A mock that is billed like a real model and records what it was sent."""

    name = "anthropic"
    model = "claude-sonnet-5-6"
    max_output_tokens = 1000

    def __init__(self, responses):
        super().__init__(responses)
        self.requests = []
        self.tool_lists = []

    async def astream(self, transcript, tools):
        self.requests.append([list(m.blocks) for m in transcript.messages])
        self.tool_lists.append([t["name"] for t in tools])
        async for event in super().astream(transcript, tools):
            yield event
