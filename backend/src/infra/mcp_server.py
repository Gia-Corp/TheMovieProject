from mcp.server.mcpserver import MCPServer

mcp = MCPServer("The Movie Project")


@mcp.tool()
def ping() -> str:
    """Responde con un texto fijo para probar que el MCP funciona."""
    return "Pong: MCP funcionando."
