"""Send one call that needs approval. Start the page first: python -m agentguard.web"""

import json
import subprocess
import sys

command = [sys.executable, "-m", "agentguard.proxy", "--policy", "policy.yaml", "--approvals", "approvals.db"]
proxy = subprocess.Popen(
    [*command, "--timeout", "120", "--", sys.executable, "demo/server.py"],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    text=True,
)
call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call"}
call["params"] = {"name": "run_shell", "arguments": {"command": "npm publish"}}
proxy.stdin.write(json.dumps(call) + "\n")
proxy.stdin.flush()
print("Waiting: open http://127.0.0.1:8790 and click Approve or Deny (2 minutes).")
print(json.loads(proxy.stdout.readline())["result"]["content"][0]["text"])
proxy.stdin.close()
proxy.wait()
