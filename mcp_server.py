"""Creative Lab MCP server over stdio (newline-delimited JSON-RPC 2.0), standard library only.

Tools: every typed creative tool (generate_image, generate_logo, vectorize_logo, generate_video, create_reel,
enhance_media, generate_voice, write, job status and cancel, asset search, export) run through the running loopback
Studio, so jobs share its queue; plus read-only engine discovery, adapters, readiness and project job status.
No tool runs shell commands. Set CREATIVE_LAB_STUDIO_URL to use a Studio on another loopback port (default 8765).
Timeline composition and queue execution appear only with CREATIVE_LAB_ENABLE_EXECUTION=1.

Register it with an assistant, for example: claude mcp add creative-lab -- <python> <path>/mcp_server.py"""
import json
import os
import sys

PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
STUDIO = os.environ.get("CREATIVE_LAB_STUDIO_URL", "http://127.0.0.1:8765")


def obj(properties=None, required=()):
    return {"type": "object", "properties": properties or {}, "required": list(required)}


def builtin():
    """name -> (description, input schema, function)"""
    import engine_manager
    import production
    import studio_doctor
    tools = {
        "discover_engines": ("Find candidate engines for a creative skill.", obj({"skill": {"type": "string"}}, ["skill"]),
                             lambda a: engine_manager.route(a["skill"])),
        "list_adapters": ("List fixed local production operations.", obj(), lambda a: production.ADAPTERS),
        "studio_readiness": ("Read local Creative Lab hardware and required tool status.", obj(), lambda a: studio_doctor.doctor()),
        "job_status": ("Read a project's production job records.", obj({"project": {"type": "string"}}, ["project"]),
                       lambda a: production.jobs(a["project"])),
    }
    if os.environ.get("CREATIVE_LAB_ENABLE_EXECUTION") == "1":
        import execution
        tools["compose_timeline"] = ("Compose local project assets using an explicit timeline manifest.",
                                     obj({"project": {"type": "string"}, "manifest": {"type": "object"}, "output": {"type": "string"}},
                                         ["project", "manifest", "output"]),
                                     lambda a: execution.timeline(a["project"], a["manifest"], a["output"]))
        tools["run_project_queue"] = ("Execute pending fixed local adapter jobs.", obj({"project": {"type": "string"}}, ["project"]),
                                      lambda a: production.work(a["project"]))
    return tools


def catalog():
    import creative_tools
    tools = builtin()
    for row in creative_tools.catalog():
        tools[row["name"]] = (row["description"] + " Runs in the local Creative Lab Studio; generation is queued, so poll "
                              "get_job_status with the returned job id.", row["input_schema"],
                              lambda a, name=row["name"]: creative_tools.call(name, a, STUDIO))
    return tools


def handle(message, tools):
    """One JSON-RPC message in, one response (or None for a notification) out."""
    method, ident, params = message.get("method"), message.get("id"), message.get("params") or {}
    if ident is None:
        return None
    if method == "initialize":
        asked = params.get("protocolVersion")
        result = {"protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0], "capabilities": {"tools": {}},
                  "serverInfo": {"name": "creative-lab", "version": "11"}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": [{"name": name, "description": text, "inputSchema": schema} for name, (text, schema, _) in tools.items()]}
    elif method == "tools/call":
        name = params.get("name")
        if name not in tools:
            return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32602, "message": f"Unknown tool: {name}"}}
        try:
            output = tools[name][2](params.get("arguments") or {})
            result = {"content": [{"type": "text", "text": json.dumps(output, indent=1, default=str)}], "isError": False}
        except Exception as error:  # reported to the assistant as a tool error, not a protocol failure
            result = {"content": [{"type": "text", "text": f"{type(error).__name__}: {error}"}], "isError": True}
    else:
        return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": f"Method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": ident, "result": result}


def serve(source=sys.stdin, sink=sys.stdout):
    tools = catalog()
    for line in source:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            reply = handle(message, tools) if isinstance(message, dict) else None
        if reply is not None:
            sink.write(json.dumps(reply) + "\n")
            sink.flush()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    serve()
