"""Resume helpers — Chapter 21.

Two things:

  1. `check_pending_tool_calls`: which side-effecting calls were interrupted
     mid-flight. The public surface on `Checkpointer` is
     `pending_tool_calls(...)`; this module wraps it in the dict shape the
     Chapter 21 example expects and avoids reaching into private attrs.
  2. `compute_idempotency_key`: the hashing function the registry uses to
     key side-effecting calls. Exposed here so tools / tests can build the
     same key without duplicating the logic.
"""
from __future__ import annotations

from .store import Checkpointer, PendingToolCall


async def check_pending_tool_calls(
    checkpointer: Checkpointer,
    session_id: str,
) -> list[dict]:
    """Return tool calls that were issued but not completed.

    The caller (the harness's resume logic) handles these: read-only tools
    can be safely discarded; mutating tools either need a `verify` hook, a
    `mark_tool_call_failed` to let the agent retry, or manual resolution.

    The returned shape is a list of dicts with keys
    `call_id`, `tool_name`, `args_json`, `started_at` — matching the
    example in the Chapter 21 'Checkpointing in the Loop' section.
    """
    pending: list[PendingToolCall] = await checkpointer.pending_tool_calls(
        session_id
    )
    return [
        {
            "call_id": p.call_id,
            "tool_name": p.tool_name,
            "args_json": p.args_json,
            "started_at": p.started_at,
        }
        for p in pending
    ]


def compute_idempotency_key(
    session_id: str,
    tool_name: str,
    args: dict,
) -> str:
    """Canonical idempotency key — delegates to `Checkpointer.compute_idempotency_key`.

    Wrapping here keeps callers from depending on the Checkpointer class
    for the computation; it's a pure function of its inputs, and the same
    shape is used by the registry on dispatch and by tests that want to
    seed the tool-call log directly.
    """
    return Checkpointer.compute_idempotency_key(session_id, tool_name, args)


async def find_completed_call(
    checkpointer: Checkpointer,
    idempotency_key: str,
) -> dict | None:
    """Return the cached result for an earlier completed call, or None.

    Convenience alias for symmetry with `check_pending_tool_calls` —
    callers that don't want to hold the `Checkpointer` handle directly can
    call this module.
    """
    return await checkpointer.find_completed_call(idempotency_key)
