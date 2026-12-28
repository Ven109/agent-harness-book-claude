# Building an AI Agent Harness from Scratch

A free, interactive book about the software around a model: loop, tools, sandbox, context, cost. Second edition.

- `frontend/` is the website (Nuxt 4, Nuxt Content). The chapters are in `frontend/content/2.chapters`.
- `harness/` is the Python code. `harness/book` has one runnable script per chapter.
- `scripts/check_quotes.py` compares every quote in the book with its source.

## Run the code

```bash
cd harness
uv sync --all-extras
uv run python book/ch02_loop.py    # no API key needed
uv run pytest -q
```

Chapter 8 and the finished agent (`book/agent.py`) need Docker. More in [`harness/README.md`](harness/README.md).

## Run the site

```bash
cd frontend
npm install
npm run dev    # http://localhost:3000
```

The site inserts code, script output and quotes at build time, so the book cannot show anything that differs from what the tests run. The directives are described in `frontend/nuxt.config.ts`.

A push to `main` publishes the site to GitHub Pages. The first edition stays readable at `/v1`.
