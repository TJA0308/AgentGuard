"""Open Claude Code with only the sandbox file tools, all behind AgentGuard: python demo/claude_demo.py"""

import json
import shutil
import subprocess
import sys

from fs_client import ROOT, SANDBOX, SERVER, make_sandbox

CONFIG = ROOT / "demo" / "claude-mcp.json"  # outside the sandbox, so the agent cannot edit it


def write_config() -> None:
    args = ["-m", "agentguard.proxy", "--policy", str(ROOT / "policy.filesystem.yaml"),
            "--log", str(ROOT / "audit.jsonl"), "--approvals", str(ROOT / "approvals.db"),
            "--", "node", str(SERVER), str(SANDBOX)]
    servers = {"files": {"command": sys.executable, "args": args}}
    CONFIG.write_text(json.dumps({"mcpServers": servers}, indent=2), encoding="utf-8")


def main() -> int:
    if not SERVER.exists():
        print("Install the filesystem server first (see README).")
        return 1
    make_sandbox()
    write_config()
    # --tools "" turns off Claude's built-in file and shell tools, which would bypass the proxy.
    command = [shutil.which("claude"), "--strict-mcp-config", "--mcp-config", str(CONFIG), "--tools", ""]
    return subprocess.run(command, cwd=SANDBOX).returncode


if __name__ == "__main__":
    raise SystemExit(main())
