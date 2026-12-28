"""`@tool` (sync) and `@async_tool` (async) decorators — Chapter 4, Appendix F.2.

`@tool` wraps a plain sync function and populates `Tool.run`.
`@async_tool` wraps an `async def` function and populates `Tool.arun`.
Both infer the JSON Schema from the function's type hints.
"""

from __future__ import annotations

import inspect
import types
import typing
from typing import Any, Awaitable, Callable, get_type_hints

from .base import SideEffect, Tool


def tool(
    name: str | None = None,
    description: str | None = None,
    side_effects: set[SideEffect] | frozenset[SideEffect] = frozenset(),
) -> Callable[[Callable[..., str]], Tool]:
    """Turn a plain sync function into a `Tool`.

    The input schema is inferred from type hints. The function's docstring
    is used as the description when none is supplied explicitly.
    """

    def wrap(fn: Callable[..., str]) -> Tool:
        actual_name = name or fn.__name__
        actual_description = description or (fn.__doc__ or "").strip()
        if not actual_description:
            raise ValueError(f"tool {actual_name!r}: description required")
        if inspect.iscoroutinefunction(fn):
            raise TypeError(
                f"@tool target must be sync; use @async_tool for {actual_name!r}"
            )
        return Tool(
            name=actual_name,
            description=actual_description,
            input_schema=_schema_from_signature(fn),
            run=fn,
            side_effects=frozenset(side_effects),
        )

    return wrap


def async_tool(
    name: str | None = None,
    description: str | None = None,
    side_effects: set[SideEffect] | frozenset[SideEffect] = frozenset(),
) -> Callable[[Callable[..., Awaitable[str]]], Tool]:
    """Turn an `async def` function into a `Tool` with `arun` populated.

    Used by chapters 13, 15, and 17 for tools that are naturally async
    (MCP calls, sub-agent spawning, lease acquisition).
    """

    def wrap(fn: Callable[..., Awaitable[str]]) -> Tool:
        actual_name = name or fn.__name__
        actual_description = description or (fn.__doc__ or "").strip()
        if not actual_description:
            raise ValueError(f"tool {actual_name!r}: description required")
        if not inspect.iscoroutinefunction(fn):
            raise TypeError(
                f"@async_tool target must be `async def`: {actual_name!r}"
            )
        return Tool(
            name=actual_name,
            description=actual_description,
            input_schema=_schema_from_signature(fn),
            arun=fn,
            side_effects=frozenset(side_effects),
        )

    return wrap


# ----------------------------------------------------------------------
# Schema inference.
# ----------------------------------------------------------------------


def _schema_from_signature(fn: Callable[..., Any]) -> dict:
    sig = inspect.signature(fn)
    hints = get_type_hints(fn)
    properties: dict[str, dict] = {}
    required: list[str] = []
    for pname, param in sig.parameters.items():
        if pname == "self":
            continue
        hint = hints.get(pname, str)
        properties[pname] = _type_to_schema(hint)
        if param.default is inspect.Parameter.empty:
            required.append(pname)
    return {
        "type": "object",
        "properties": properties,
        "required": required,
    }


def _type_to_schema(t: Any) -> dict:
    origin = typing.get_origin(t)
    if origin is typing.Union or origin is types.UnionType:
        args = [a for a in typing.get_args(t) if a is not type(None)]
        if len(args) == 1:
            return _type_to_schema(args[0])
    if t is str:
        return {"type": "string"}
    if t is int:
        return {"type": "integer"}
    if t is float:
        return {"type": "number"}
    if t is bool:
        return {"type": "boolean"}
    if t is list or origin is list:
        inner_args = typing.get_args(t)
        inner = inner_args[0] if inner_args else str
        return {"type": "array", "items": _type_to_schema(inner)}
    if t is dict or origin is dict:
        return {"type": "object"}
    return {"type": "string"}  # conservative fallback
