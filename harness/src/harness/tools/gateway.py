"""Two fixed tools that reach any number of others (Chapter 13).

Changing the tool list between turns changes the start of the prompt, which
throws away the whole prompt cache. A gateway keeps the list constant: the
model looks a tool up with `search_tools` and runs it with `call_tool`.
"""

from __future__ import annotations

import json

from .base import Tool
from .decorator import async_tool, tool
from .registry import ToolRegistry
from .selector import ToolCatalog


class GatewayError(Exception):
    """The inner call failed. The message is what the model should read."""


# snippet: tool_gateway
def tool_gateway(catalog: ToolCatalog, registry: ToolRegistry) -> list[Tool]:
    """`registry` holds the catalog's tools and the guards that protect them."""

    @tool(side_effects={"read"})
    def search_tools(query: str, limit: int = 5) -> str:
        """Find tools by what they do. Returns names, descriptions, schemas.

        Call this before `call_tool` unless you already know the schema.
        """
        found = catalog.select(query, k=max(1, min(limit, 20)))
        return "\n".join(json.dumps(t.schema_for_provider()) for t in found)

    @async_tool()
    async def call_tool(name: str, arguments: dict) -> str:
        """Run a tool found with `search_tools`.

        name: the exact tool name. arguments: an object matching its schema.
        """
        # The inner registry validates and asks for permission under the real
        # tool's name, so the gateway is not a way around the rules.
        result = await registry.adispatch(name, arguments, f"gw-{name}")
        if result.is_error:
            raise GatewayError(result.content)
        return result.content

    return [search_tools, call_tool]
# endsnippet
