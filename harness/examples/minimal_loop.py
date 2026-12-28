"""The smallest agent that works (Chapter 2). Needs an Anthropic API key.

    uv run --extra anthropic python examples/minimal_loop.py
"""
# snippet: minimal_loop
from anthropic import Anthropic

TOOLS = [{
    "name": "read_file",
    "description": "Read a text file and return its contents.",
    "input_schema": {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
    },
}]


def read_file(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def run(task: str, client: Anthropic, max_turns: int = 10) -> str:
    messages = [{"role": "user", "content": task}]
    for _ in range(max_turns):
        reply = client.messages.create(
            model="claude-sonnet-5-6", max_tokens=16_000,
            tools=TOOLS, messages=messages,
        )
        messages.append({"role": "assistant", "content": reply.content})
        calls = [block for block in reply.content if block.type == "tool_use"]
        if not calls:
            return "".join(b.text for b in reply.content if b.type == "text")
        messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": call.id,
             "content": read_file(**call.input)}
            for call in calls
        ]})
    raise RuntimeError(f"no answer after {max_turns} turns")
# endsnippet


if __name__ == "__main__":
    print(run("Summarize README.md in one sentence.", Anthropic()))
