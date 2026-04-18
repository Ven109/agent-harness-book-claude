"""ToolRegistry.adispatch — Chapters 4, 6, 14, Appendix F.2.

- Ch 4 introduces `dispatch` (structured errors, close-match suggestions).
- Ch 6 adds schema validation + loop detection before dispatch.
- Ch 14 promotes the primary entry point to async `adispatch` with
  PermissionManager integration. (The manager itself is in another
  batch; this registry type-hints it via `typing.TYPE_CHECKING`.)
- Appendix F.2 settles on `adispatch` as the primary entry point:
  await `tool.arun` if set, else run `tool.run` on the default
  thread pool via `asyncio.to_thread` so blocking I/O never stalls
  the event loop.
"""

from __future__ import annotations

import asyncio
import difflib
import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..messages import ToolResult
from .base import Tool
from .validation import ValidationError, validate


if TYPE_CHECKING:  # pragma: no cover - imports resolved by other batches
    from ..permissions.manager import PermissionManager


MAX_REPEAT_CALLS = 3  # same (tool, args) this many times → halt


@dataclass
class ToolRegistry:
    """Holds tools, renders their schemas, dispatches calls by name."""

    tools: dict[str, Tool] = field(default_factory=dict)
    permission_manager: "PermissionManager | None" = field(default=None)
    checkpointer: Any | None = field(default=None)
    session_id: str | None = field(default=None)
    _call_history: list[tuple[str, str]] = field(default_factory=list, init=False)

    def __init__(
        self,
        tools: list[Tool] | dict[str, Tool] | None = None,
        *,
        permission_manager: "PermissionManager | None" = None,
        checkpointer: Any | None = None,
        session_id: str | None = None,
    ) -> None:
        self.tools = {}
        self.permission_manager = permission_manager
        self.checkpointer = checkpointer
        self.session_id = session_id
        self._call_history = []
        if tools is None:
            return
        if isinstance(tools, dict):
            for t in tools.values():
                self.add(t)
        else:
            for t in tools:
                self.add(t)

    # ------------------------------------------------------------------
    # Registration / rendering.
    # ------------------------------------------------------------------

    def add(self, tool: Tool) -> None:
        if tool.name in self.tools:
            raise ValueError(f"duplicate tool name: {tool.name}")
        self.tools[tool.name] = tool

    def schemas(self) -> list[dict]:
        return [t.schema_for_provider() for t in self.tools.values()]

    # ------------------------------------------------------------------
    # Primary async dispatch (Appendix F.2).
    # ------------------------------------------------------------------

    async def adispatch(self, name: str, args: dict, call_id: str) -> ToolResult:
        """Dispatch a tool call and return a structured result.

        The registry never raises — unknown tools, validation errors,
        detected loops, permission denials, and tool exceptions are all
        converted to `ToolResult(..., is_error=True)` so the model gets
        a chance to recover on the next turn.
        """
        if name not in self.tools:
            return self._unknown_tool(name, call_id)

        tool = self.tools[name]
        errors = validate(args, tool.input_schema)
        if errors:
            return self._validation_failure(name, errors, call_id)

        # Permission gate (Ch 14). The manager itself ships in another batch.
        if self.permission_manager is not None:
            outcome = await self.permission_manager.check(tool, args)
            if getattr(outcome, "decision", None) == "deny":
                return ToolResult(
                    call_id=call_id,
                    content=f"{name}: permission denied — {outcome.reason}",
                    is_error=True,
                )

        self._record(name, args)
        loop_result = self._check_loop(name, args, call_id)
        if loop_result is not None:
            return loop_result

        try:
            if tool.arun is not None:
                content = await tool.arun(**args)
            else:
                # Sync tool — run on the default thread pool so blocking
                # I/O doesn't freeze the event loop.
                assert tool.run is not None  # enforced in Tool.__post_init__
                content = await asyncio.to_thread(tool.run, **args)
        except Exception as e:
            return ToolResult(
                call_id=call_id,
                content=f"{name} raised {type(e).__name__}: {e}",
                is_error=True,
            )
        return ToolResult(call_id=call_id, content=content)

    # ------------------------------------------------------------------
    # Helpers.
    # ------------------------------------------------------------------

    def _unknown_tool(self, name: str, call_id: str) -> ToolResult:
        # Cutoff=0.5 is deliberately lenient: it matches 'calculator' → 'calc'
        # (Ch 6's canonical test case). The default 0.6 misses that.
        close = difflib.get_close_matches(
            name, list(self.tools.keys()), n=1, cutoff=0.5
        )
        suggestion = f" Did you mean {close[0]!r}?" if close else ""
        return ToolResult(
            call_id=call_id,
            content=(
                f"unknown tool: {name!r}.{suggestion} "
                f"Available: {sorted(self.tools.keys())}"
            ),
            is_error=True,
        )

    def _validation_failure(
        self, name: str, errors: list[ValidationError], call_id: str
    ) -> ToolResult:
        summary = "; ".join(str(e) for e in errors)
        return ToolResult(
            call_id=call_id,
            content=f"{name}: invalid arguments. {summary}",
            is_error=True,
        )

    def _record(self, name: str, args: dict) -> None:
        self._call_history.append((name, json.dumps(args, sort_keys=True)))
        if len(self._call_history) > 100:
            self._call_history = self._call_history[-100:]

    def _check_loop(
        self, name: str, args: dict, call_id: str
    ) -> ToolResult | None:
        key = (name, json.dumps(args, sort_keys=True))
        window = self._call_history[-MAX_REPEAT_CALLS:]
        repeats = sum(1 for k in window if k == key)
        if repeats >= MAX_REPEAT_CALLS:
            return ToolResult(
                call_id=call_id,
                content=(
                    f"tool-call loop detected: {name} called with identical "
                    f"arguments {MAX_REPEAT_CALLS} times in a row. "
                    "Try a different approach or different arguments, or "
                    "stop and return your current best answer."
                ),
                is_error=True,
            )
        return None
