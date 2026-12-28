"""Chapter 15: a tool from a separate process, behind our own guards."""
import asyncio
import sys

from harness.mcp.client import MCPClient, MCPServerConfig
from harness.mcp.tools import wrap_mcp_tools
from harness.permissions.manager import PermissionManager, by_side_effect
from harness.tools.registry import ToolRegistry
from workshop import HERE


async def main():
    config = MCPServerConfig(name="stock", command=sys.executable,
                             args=[str(HERE / "ch15_mcp_server.py")])
    async with MCPClient() as client:
        await client.connect(config)
        tool = wrap_mcp_tools(client)[0]
        print("tool:   ", tool.name)
        print("counts as:", ", ".join(sorted(tool.side_effects)))
        for answer in ("deny", "allow"):
            gate = PermissionManager(by_side_effect(), human_prompt=lambda _request: answer)
            registry = ToolRegistry([tool], permission_manager=gate)
            result = await registry.adispatch(tool.name, {"product": "mug"}, "c1")
            print(f"\nuser says {answer}:\n{result.content}")


asyncio.run(main())
