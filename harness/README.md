# harness

The Python code of *Building an AI Agent Harness from Scratch*.

```bash
uv sync --all-extras
uv run python book/ch01_three_ways.py
uv run pytest -q
```

## `book/`: one script per chapter

Each script is complete and runs without an API key. A stand-in model replays prepared decisions; files, tools, tests and limits are real. `book/output` holds what each script prints, and `tests/test_book.py` compares the two. After an intended change:

```bash
UPDATE_BOOK=1 uv run pytest tests/test_book.py
```

Chapters 2, 5, 9, 14 and `agent.py` accept `--live` and then use Claude with your `ANTHROPIC_API_KEY`.

`book/agent.py` is the finished agent. It works in a Docker sandbox, with a budget:

```bash
uv run --extra anthropic python book/agent.py --live --dir ~/project-copy --budget 1.00 "Fix the failing test"
```

## `src/harness/`: the parts

| Module | Does | Chapter |
|---|---|---|
| `agent.py` | the loop | 2, 22 |
| `messages.py`, `providers/` | own message format, adapters | 3 |
| `tools/` | tool calls, checks, tool search | 4, 13, 15 |
| `observability/` | traces | 5 |
| `evals/` | running, comparing, removing parts | 6, 21, 22 |
| `cost/` | prices and budgets | 7, 20 |
| `sandbox.py` | Docker container per command | 8 |
| `permissions/` | policies, marking untrusted text | 9 |
| `context/` | measuring, compaction, handoff | 10, 11, 16 |
| `memory.py` | notes across sessions | 12 |
| `skills.py` | instructions loaded on demand | 14 |
| `mcp/` | tools from MCP servers | 15 |
| `plans/` | plans and evaluators | 16 |
| `subagents/`, `leases/` | helpers and shared files | 17 |
| `checkpoint/` | surviving crashes | 18 |
