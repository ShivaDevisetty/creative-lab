"""Optional MCP stdio server. Install reviewed mcp SDK separately."""
from mcp.server.fastmcp import FastMCP
import engine_manager
import production
mcp=FastMCP("Creative Lab")
@mcp.tool()
def discover_engines(skill: str) -> list:
    """Find candidate engines for a creative skill."""
    return engine_manager.route(skill)
@mcp.tool()
def list_adapters() -> dict:
    """List fixed local production operations."""
    return production.ADAPTERS
@mcp.tool()
def job_status(project: str) -> list:
    """Read local project job status."""
    return production.jobs(project)
if __name__=="__main__":
    mcp.run(transport="stdio")
