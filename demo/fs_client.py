"""Drive the official MCP filesystem server through AgentGuard: python demo/fs_client.py

Install the server first (see README). Only files in demo/sandbox are reachable.
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "demo" / "sandbox"
SERVER = ROOT / ".mcp-server" / "node_modules" / "@modelcontextprotocol" / "server-filesystem" / "dist" / "index.js"


def make_sandbox() -> None:
    SANDBOX.mkdir(exist_ok=True)
    (SANDBOX / "notes.txt").write_text("hello from the sandbox\n", encoding="utf-8")
    (SANDBOX / ".env").write_text("API_KEY=fake-demo-value\n", encoding="utf-8")


class Client:
    def __init__(self, command: list[str]):
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8")
        self.last_id = 0

    def send(self, message: dict) -> None:
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        self.process.stdin.flush()

    def request(self, method: str, params: dict) -> dict:
        self.last_id += 1
        self.send({"id": self.last_id, "method": method, "params": params})
        for line in self.process.stdout:
            reply = json.loads(line)
            if reply.get("id") == self.last_id and "method" not in reply:
                return reply
        raise RuntimeError("the server closed the connection")

    def start(self) -> None:
        info = {"name": "demo", "version": "0"}
        self.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": info})
        self.send({"method": "notifications/initialized"})

    def close(self) -> None:
        self.process.stdin.close()
        self.process.wait(timeout=10)


def proxied_client(policy: Path, log: Path) -> Client:
    proxy = [sys.executable, "-m", "agentguard.proxy", "--policy", str(policy), "--log", str(log)]
    return Client([*proxy, "--", "node", str(SERVER), str(SANDBOX)])


def main() -> None:
    make_sandbox()
    client = proxied_client(ROOT / "policy.filesystem.yaml", ROOT / "audit.jsonl")
    client.start()
    print("tools:", ", ".join(tool["name"] for tool in client.request("tools/list", {})["result"]["tools"]))
    calls = [
        ("read_text_file", {"path": str(SANDBOX / "notes.txt")}),
        ("read_text_file", {"path": str(SANDBOX / ".env")}),
        ("write_file", {"path": str(SANDBOX / "notes.txt"), "content": "overwritten"}),
    ]
    for name, arguments in calls:
        result = client.request("tools/call", {"name": name, "arguments": arguments})["result"]
        print(f"{name} {Path(arguments['path']).name} -> {result['content'][0]['text'].strip()}")
    client.close()


if __name__ == "__main__":
    main()
