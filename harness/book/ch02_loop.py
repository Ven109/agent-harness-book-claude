"""Chapter 2: the whole agent. Runs with --live if you have an API key."""
from workshop import FIX, LIVE, new_shop, run_tests_in, scripted_client

shop = new_shop()


def read_file(path):
    return (shop / path).read_text()


def edit_file(path, old, new):
    text = (shop / path).read_text()
    (shop / path).write_text(text.replace(old, new))
    return f"edited {path}"


def run_tests():
    return run_tests_in(shop)


def schema(**fields):
    return {"type": "object", "required": list(fields),
            "properties": {name: {"type": "string", "description": text}
                           for name, text in fields.items()}}


FUNCTIONS = {"read_file": read_file, "edit_file": edit_file, "run_tests": run_tests}
TOOLS = [
    {"name": "read_file", "description": "Read a project file.",
     "input_schema": schema(path="Relative path, such as cart.py")},
    {"name": "edit_file", "description": "Replace text in a project file.",
     "input_schema": schema(path="Relative path", old="Exact text to replace", new="New text")},
    {"name": "run_tests", "description": "Run all tests.", "input_schema": schema()},
]


# snippet: loop
def run(client, task, max_turns=10):
    messages = [{"role": "user", "content": task}]
    for _ in range(max_turns):
        reply = client.messages.create(
            model="claude-sonnet-5-6", max_tokens=16_000, tools=TOOLS, messages=messages,
        )
        messages.append({"role": "assistant", "content": reply.content})
        calls = [block for block in reply.content if block.type == "tool_use"]
        if not calls:
            return "".join(b.text for b in reply.content if b.type == "text")
        results = []
        for call in calls:
            print(f"-> {call.name}")
            output = FUNCTIONS[call.name](**call.input)
            results.append({"type": "tool_result", "tool_use_id": call.id, "content": output})
        messages.append({"role": "user", "content": results})
    raise RuntimeError(f"no answer after {max_turns} turns")
# endsnippet


def call(name, **args):
    return [{"type": "tool_use", "id": f"id-{name}", "name": name, "input": args}]


if LIVE:
    from anthropic import Anthropic

    client = Anthropic()
else:
    client = scripted_client(
        call("run_tests"), call("read_file", path="cart.py"), call("edit_file", **FIX),
        call("run_tests"), [{"type": "text", "text": "Fixed. The discount is now a percentage."}],
    )

print("before:", run_tests())
print(run(client, "A test in this project fails. Find the bug and fix it."))
print("after: ", run_tests())
