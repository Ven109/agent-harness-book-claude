"""Wrap MCP-exposed tools as async `Tool` instances (Chapter 13 + Appendix F.2).

Each MCP tool becomes a `Tool` that sets `arun` — **never** sync `run`
with an `asyncio.run(...)` inside. Wrapping a coroutine with
`asyncio.run` inside a sync callback is exactly the bug Appendix F.2
fixes: when the registry's `adispatch` is already inside an event loop,
a nested `asyncio.run(...)` raises `RuntimeError: asyncio.run() cannot be
called from a running event loop`. Setting `arun` lets the registry
`await` the coroutine directly.

Side-effect tags default to the pessimistic `{"network", "mutate"}`. If
an MCP server provides annotations, we tighten them: `readOnlyHint` maps
to `{"read", "network"}` and `destructiveHint` keeps `{"network",
"mutate"}`. Filesystem servers should be tagged explicitly by the caller
via `PER_TOOL_OVERRIDES` so the path-allowlist policy gates them too.
"""

from __future__ import annotations

from collections.abc import Iterable

from ..permissions.trust import label_untrusted
from ..tools.base import SideEffect, Tool
from .client import MCPClient, MCPTool


# Pessimistic default: any MCP tool without annotations is treated as
# network+mutate. Callers that know more can pass overrides.
DEFAULT_SIDE_EFFECTS: frozenset[SideEffect] = frozenset({"network", "mutate"})


# snippet: mcp_side_effects
def _side_effects_from_annotations(
    annotations: object,
) -> frozenset[SideEffect] | None:
    """Translate MCP annotations (if provided) into our SideEffect set."""
    if annotations is None:
        return None
    get = (
        annotations.get if isinstance(annotations, dict)
        else lambda k, default=None: getattr(annotations, k, default)
    )
    if get("read_only_hint", False) or get("readOnlyHint", False):
        return frozenset({"read", "network"})
    return frozenset({"network", "mutate"})
# endsnippet


def wrap_mcp_tools(
    client: MCPClient,
    *,
    per_tool_overrides: dict[str, Iterable[SideEffect]] | None = None,
    default_side_effects: Iterable[SideEffect] = DEFAULT_SIDE_EFFECTS,
) -> list[Tool]:
    """Return a `Tool` for every MCP tool the client has discovered.

    `per_tool_overrides` maps a qualified tool name (e.g.
    `"mcp__fs__read_file"`) to its side-effect set. This is the
    deployment-specific seam Chapter 14's permission layer leans on.
    """
    overrides = {
        name: frozenset(effects) for name, effects in (per_tool_overrides or {}).items()
    }
    default = frozenset(default_side_effects)
    return [
        _wrap_one(client, mt, overrides=overrides, default=default)
        for mt in client.tools()
    ]


def _wrap_one(
    client: MCPClient,
    mcp_tool: MCPTool,
    *,
    overrides: dict[str, frozenset[SideEffect]] | None = None,
    default: frozenset[SideEffect] = DEFAULT_SIDE_EFFECTS,
) -> Tool:
    """Wrap a single discovered MCP tool as an async harness `Tool`."""
    overrides = overrides or {}

    if mcp_tool.name in overrides:
        side_effects = overrides[mcp_tool.name]
    else:
        annotation_tags = _side_effects_from_annotations(
            getattr(mcp_tool, "annotations", None)
        )
        side_effects = annotation_tags if annotation_tags is not None else default

    qualified_name = mcp_tool.name

    async def arun(**kwargs: object) -> str:
        output = await client.call(qualified_name, dict(kwargs))
        return label_untrusted(output, qualified_name)

    description = (
        mcp_tool.description
        or f"MCP tool {qualified_name!r} from server {mcp_tool.server!r}"
    )

    return Tool(
        name=qualified_name,
        description=description,
        input_schema=mcp_tool.input_schema or {"type": "object", "properties": {}},
        arun=arun,
        side_effects=side_effects,
    )
