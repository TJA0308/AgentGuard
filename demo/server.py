"""A pretend MCP server. It never touches your files or runs anything; it only says what it would do."""

import json
import sys

TOOLS = ["read_file", "delete_file", "run_shell"]

for line in sys.stdin:
    msg = json.loads(line)
    if "id" not in msg:
        continue
    if msg["method"] == "initialize":
        result = {
            "protocolVersion": msg["params"].get("protocolVersion", "2025-06-18"),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "demo", "version": "0"},
        }
    elif msg["method"] == "tools/list":
        result = {"tools": [{"name": n, "inputSchema": {"type": "object"}} for n in TOOLS]}
    elif msg["method"] == "tools/call":
        text = f"(pretend) ran {msg['params']['name']} with {msg['params'].get('arguments')}"
        result = {"content": [{"type": "text", "text": text}]}
    else:
        result = {}
    print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}), flush=True)
