"""Chapter 15: a small MCP server. Started by ch15_mcp.py, not by hand."""
from mcp.server.mcpserver import MCPServer

server = MCPServer("stock")


@server.tool()
def stock_level(product: str) -> str:
    """How many pieces of a product are left."""
    return {"mug": "12 left", "shirt": "sold out"}.get(product, "unknown product")


if __name__ == "__main__":
    server.run()
