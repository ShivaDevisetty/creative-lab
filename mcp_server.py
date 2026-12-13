"""Optional MCP stdio server. Install reviewed mcp SDK separately."""
from mcp.server.fastmcp import FastMCP
import engine_manager
import production
import studio_doctor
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
def studio_readiness() -> dict:
    """Read local Creative Lab hardware and required tool status."""
    return studio_doctor.doctor()

@mcp.tool()
def job_status(project: str) -> list:
    """Read local project job status."""
    return production.jobs(project)
@mcp.tool()
def list_creative_tools() -> list:
    """List the typed creative tools (image, logo, video, reel, voice, writing, jobs, assets, export) and their JSON schemas."""
    import creative_tools
    return creative_tools.catalog()

@mcp.tool()
def creative_tool(name: str, arguments: dict) -> dict:
    """Run one typed creative tool through the running local Studio. Arguments are validated against the tool's schema;
    no tool runs shell commands. Generation is queued; poll get_job_status with the returned job id."""
    import creative_tools
    if name not in creative_tools.TOOLS:
        raise ValueError("Unknown creative tool")
    return creative_tools.call(name, arguments)
import os
if os.environ.get("CREATIVE_LAB_ENABLE_EXECUTION")=="1":
    import execution
    @mcp.tool()
    def compose_timeline(project: str, manifest: dict, output: str) -> dict:
        """Compose local project assets using an explicit timeline manifest."""
        return execution.timeline(project,manifest,output)
    @mcp.tool()
    def run_project_queue(project: str) -> list:
        """Execute pending fixed local adapter jobs."""
        return production.work(project)
if __name__=="__main__":
    mcp.run(transport="stdio")
