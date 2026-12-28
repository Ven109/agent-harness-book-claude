"""Chapter 3: one conversation of our own, translated for two providers."""
import json

from harness.cost.pricing import Usage, price_for
from harness.messages import Message, ToolCall, ToolResult, Transcript
from harness.providers.anthropic import _to_anthropic
from harness.providers.openai import _to_responses_input
import workshop  # noqa: F401 - offline token counting

chat = Transcript(system="You fix bugs.")
chat.append(Message.user_text("Why does the test fail?"))
chat.append(Message.assistant_tool_call(ToolCall("c1", "read_file", {"path": "cart.py"})))
chat.append(Message.tool_result(ToolResult("c1", "def total(...): ...")))

print("Anthropic Messages:")
for message in chat.messages:
    print(" ", json.dumps(_to_anthropic(message)))

print("OpenAI Responses:")
for message in chat.messages:
    for item in _to_responses_input(message):
        print(" ", json.dumps(item))

# Saving and loading must not change anything, or Chapter 18 cannot work.
assert Transcript.from_dict(json.loads(json.dumps(chat.to_dict()))).to_dict() == chat.to_dict()

# The same call, reported by each provider in its own way: 10,000 input
# tokens, 8,000 of them from the cache.
anthropic_says = {"input_tokens": 2_000, "cache_read_input_tokens": 8_000}
openai_says = {"input_tokens": 10_000, "cached_tokens": 8_000}
ours = Usage(input_tokens=sum(anthropic_says.values()), output_tokens=500, cache_read_tokens=8_000)
assert ours.input_tokens == openai_says["input_tokens"]
print(f"cost: ${price_for('claude-sonnet-5-6').cost(ours):.4f}")
