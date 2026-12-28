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
    loop_guard: Any | None = field(default=None)
    _call_history: list[tuple[str, str]] = field(default_factory=list, init=False)

    def __init__(
        self,
        tools: list[Tool] | dict[str, Tool] | None = None,
        *,
        permission_manager: "PermissionManager | None" = None,
        checkpointer: Any | None = None,
        session_id: str | None = None,
        loop_guard: Any | None = None,
    ) -> None:
        self.tools = {}
        self.permission_manager = permission_manager
        self.checkpointer = checkpointer
        self.session_id = session_id
        self.loop_guard = loop_guard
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

    def with_guards(
        self,
        permission_manager: PermissionManager | None,
        checkpointer: Any | None,
        session_id: str | None,
    ) -> ToolRegistry:
        """This registry plus the run's guards. Its own settings win."""
        guarded = ToolRegistry(
            self.tools,
            permission_manager=self.permission_manager or permission_manager,
            checkpointer=self.checkpointer or checkpointer,
            session_id=self.session_id or session_id,
            loop_guard=self.loop_guard,
        )
        guarded._call_history = self._call_history  # shared across turns
        return guarded

    def schemas(self) -> list[dict]:
        return [t.schema_for_provider() for t in self.tools.values()]

    # ------------------------------------------------------------------
    # Primary async dispatch (Appendix F.2).
    # ------------------------------------------------------------------

    # snippet: adispatch
    async def adispatch(self, name: str, args: dict, call_id: str) -> ToolResult:
        """Run one tool call through every guard. Never raises.

        Unknown tools, bad arguments, denials, loops and exceptions all come
        back as error results, so the model can read them and recover.
        """
        if name not in self.tools:
            return self._unknown_tool(name, call_id)
        tool = self.tools[name]

        if errors := validate(args, tool.input_schema):
            return self._validation_failure(name, errors, call_id)
        if self._is_loop(name, args):
            return self._loop_failure(name, call_id)
        if self.permission_manager is not None:
            outcome = await self.permission_manager.check(tool, args)
            if outcome.decision != "allow":  # fail closed on anything unexpected
                return ToolResult(
                    call_id, f"{name}: permission denied: {outcome.reason}",
                    is_error=True,
                )

        # Side effects are logged before they run, and replayed, not repeated.
        store, session_id = self.checkpointer, self.session_id
        if not tool.side_effects & {"write", "mutate"}:
            store = None
        if store is not None and session_id is not None:
            key = store.compute_idempotency_key(session_id, name, args)
            prior = await store.find_unsaved_call(session_id, key)
            if prior is not None and prior["status"] == "completed":
                return ToolResult(
                    call_id,
                    f"[already done as {prior['call_id']}] {prior['result_text']}",
                )
            if prior is not None:
                return ToolResult(
                    call_id,
                    f"{name}: this exact call was interrupted earlier and its "
                    "outcome is unknown. Check the current state before retrying.",
                    is_error=True,
                )
            await store.record_tool_call_issued(session_id, call_id, name, args, key)

        try:
            if tool.arun is not None:
                content = await tool.arun(**args)
            else:
                # A thread keeps blocking I/O off the event loop.
                assert tool.run is not None
                content = await asyncio.to_thread(tool.run, **args)
            result = ToolResult(call_id, content)
        except Exception as e:  # noqa: BLE001 - the model gets the error
            result = ToolResult(
                call_id, f"{name} raised {type(e).__name__}: {e}", is_error=True
            )

        if store is not None and session_id is not None:
            await store.record_tool_call_result(
                session_id, call_id, result.content, not result.is_error
            )
        return result
    # endsnippet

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

    def _is_loop(self, name: str, args: dict) -> bool:
        """Record the call; True if it repeats the last ones exactly."""
        if self.loop_guard is not None:
            looping = self.loop_guard.is_looping(name, args)
            self.loop_guard.record_call(name, args)
            return looping
        self._call_history.append((name, json.dumps(args, sort_keys=True)))
        del self._call_history[:-MAX_REPEAT_CALLS]
        return (
            len(self._call_history) == MAX_REPEAT_CALLS
            and len(set(self._call_history)) == 1
        )

    def _loop_failure(self, name: str, call_id: str) -> ToolResult:
        return ToolResult(
            call_id,
            f"tool-call loop detected: {name} was called repeatedly with "
            "identical arguments. Try different arguments, another tool, or "
            "give your current best answer.",
            is_error=True,
        )
