"""Contextvar plumbing for the current SessionContext — Chapter 18.

`contextvars` (not thread-locals) because the harness is async and uses
`asyncio.gather` for parallel sub-agents. A thread-local would leak contexts
between concurrent coroutines on the same thread; `contextvars` integrates
with the event loop and is copied on task creation, so each task sees its
own view.
"""
from __future__ import annotations

from contextvars import ContextVar

from .tracing import SessionContext


_current: ContextVar[SessionContext | None] = ContextVar(
    "harness_session_ctx", default=None
)


def set_current(ctx: SessionContext) -> None:
    """Install `ctx` as the current session context for this task.

    Called by `arun` at the top of a run, and by sub-agent runs when they
    begin. Because `contextvars` are copied at task creation, each
    `asyncio.create_task(...)` call automatically isolates its own view.
    """
    _current.set(ctx)


def get_current_session_context() -> SessionContext:
    """Return the current SessionContext.

    Raises `RuntimeError` when no context has been set — callers that want
    an optional lookup should catch this. The spawner (Ch 15) falls back to
    a fresh `SessionContext()` when none is installed, so sub-agents still
    emit spans in standalone tests.
    """
    ctx = _current.get()
    if ctx is None:
        raise RuntimeError("no session context; call arun with one")
    return ctx
