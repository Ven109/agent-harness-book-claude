"""MCPClient — stdio-based Model Context Protocol client (Chapter 13).

Spawns one or more MCP servers as subprocesses over stdio, initializes the
session, lists their tools, and exposes a `call()` helper that routes a
qualified tool name (`mcp__<server>__<raw>`) to the right session.

Lifecycle is managed via a single `AsyncExitStack` so that `close()`
tears every subprocess down in reverse order. The `mcp` package is
imported lazily inside `connect()` to keep it an optional dependency.
"""

from __future__ import annotations

from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from typing import Any


@dataclass
class MCPServerConfig:
    """Describes one MCP server to spawn.

    `name` is the logical name used in tool prefixes (`mcp__<name>__<raw>`).
    Names must be unique across a single `MCPClient` instance.
    """

    name: str
    command: str
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    # A server describes its own tools. Believe "read only" only from servers
    # you trust, because the permission gate acts on it.
    trust_annotations: bool = False


@dataclass(frozen=True)
class MCPTool:
    """A tool surfaced by an MCP server."""

    server: str
    name: str       # qualified: `mcp__<server>__<raw>`
    raw_name: str   # the server-local name
    description: str
    input_schema: dict
    annotations: Any | None = None  # None unless the server is trusted


class MCPToolError(Exception):
    """The server reported a tool failure. The registry marks it as an error."""


def _field(obj: Any, *names: str) -> Any:
    """Read the first name that exists.

    SDK 2.x renamed the wire's camelCase to snake_case. A plain getattr with
    a default would turn that rename into empty schemas without any error.
    """
    for name in names:
        if hasattr(obj, name):
            return getattr(obj, name)
    raise AttributeError(f"{type(obj).__name__} has none of {names}")


class MCPClient:
    """Manages one or more MCP stdio sessions and their tools."""

    def __init__(self) -> None:
        self._exit_stack = AsyncExitStack()
        self._sessions: dict[str, Any] = {}   # name -> ClientSession
        self._tools: dict[str, MCPTool] = {}  # qualified name -> tool
        self._entered = False

    async def __aenter__(self) -> "MCPClient":
        await self._exit_stack.__aenter__()
        self._entered = True
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def connect(self, config: MCPServerConfig) -> None:
        """Spawn an MCP server, initialize the session, and register its tools."""
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        if config.name in self._sessions:
            raise ValueError(f"duplicate MCP server name: {config.name!r}")

        if not self._entered:
            # allow connect() without a surrounding `async with`; enter the
            # stack lazily so close() still works symmetrically
            await self._exit_stack.__aenter__()
            self._entered = True

        params = StdioServerParameters(
            command=config.command,
            args=list(config.args),
            env=dict(config.env) or None,
        )
        transport = await self._exit_stack.enter_async_context(
            stdio_client(params)
        )
        read_stream, write_stream = transport

        session = await self._exit_stack.enter_async_context(
            ClientSession(read_stream, write_stream)
        )
        await session.initialize()

        listing = await session.list_tools()
        for raw_tool in listing.tools:
            qualified = f"mcp__{config.name}__{raw_tool.name}"
            raw_schema = _field(raw_tool, "input_schema", "inputSchema")
            input_schema = (
                dict(raw_schema) if isinstance(raw_schema, dict) and raw_schema
                else {"type": "object", "properties": {}}
            )
            self._tools[qualified] = MCPTool(
                server=config.name,
                name=qualified,
                raw_name=raw_tool.name,
                description=raw_tool.description or "",
                input_schema=input_schema,
                annotations=raw_tool.annotations if config.trust_annotations else None,
            )
        self._sessions[config.name] = session

    async def call(self, qualified_name: str, args: dict) -> str:
        """Invoke a tool by its qualified name and return the result as text."""
        mcp_tool = self._tools.get(qualified_name)
        if mcp_tool is None:
            raise KeyError(f"unknown MCP tool: {qualified_name}")
        session = self._sessions[mcp_tool.server]
        result = await session.call_tool(mcp_tool.raw_name, args)

        parts: list[str] = []
        for c in getattr(result, "content", []) or []:
            c_type = getattr(c, "type", None)
            if c_type == "text":
                parts.append(getattr(c, "text", "") or "")
            else:
                parts.append(str(c))

        text = "\n".join(parts).strip()
        if _field(result, "is_error", "isError"):
            raise MCPToolError(text or "(no error text)")
        return text

    def tools(self) -> list[MCPTool]:
        """Return all tools discovered across every connected server."""
        return list(self._tools.values())

    def server_names(self) -> list[str]:
        return list(self._sessions.keys())

    async def close(self) -> None:
        """Tear down every session and subprocess in reverse order."""
        if not self._entered:
            return
        try:
            await self._exit_stack.aclose()
        finally:
            self._sessions.clear()
            self._tools.clear()
            self._entered = False
