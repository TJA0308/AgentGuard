"""stdio proxy: python -m agentguard.proxy --policy policy.yaml -- <server command>

MCP over stdio is one JSON-RPC message per line. Only tools/call is checked.
"""

import argparse
import json
import subprocess
import sys
import threading

from .audit import AuditLog
from .policy import decide, load_policy


def check(line: bytes, rules, log, decider=decide) -> tuple[bytes | None, bytes | None]:
    """Handle one client message. Returns (to_server, to_client); either may be None."""
    try:
        msg = json.loads(line)
    except ValueError:
        return None, _error(None, -32700, "AgentGuard: invalid JSON")
    if not isinstance(msg, dict):
        return None, _error(None, -32600, "AgentGuard: batches are not supported")

    # Forward our own serialization, so the server sees exactly what was checked.
    forward = (json.dumps(msg) + "\n").encode()
    if msg.get("method") != "tools/call":
        return forward, None

    try:
        params = msg["params"]
        tool, arguments = params["name"], params.get("arguments") or {}
        if not isinstance(tool, str) or not isinstance(arguments, dict):
            raise TypeError("malformed tool call")
        decision = decider(rules, tool, arguments)
        effect, reason = decision.effect, decision.reason
    except Exception as exc:  # fail closed: any error blocks the call
        tool, arguments, effect, reason = "?", {}, "deny", f"policy check failed: {exc}"

    log.append(tool, arguments, effect, reason)
    if effect == "allow":
        return forward, None
    if "id" not in msg:  # a notification gets no reply
        return None, None
    text = f"AgentGuard blocked this call ({effect}): {reason}"
    result = {"content": [{"type": "text", "text": text}], "isError": True}
    return None, _encode({"jsonrpc": "2.0", "id": msg["id"], "result": result})


def _encode(msg: dict) -> bytes:
    return (json.dumps(msg) + "\n").encode()


def _error(msg_id, code: int, message: str) -> bytes:
    return _encode({"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--policy", required=True)
    parser.add_argument("--log", default="audit.jsonl")
    parser.add_argument("server", nargs="+", help="command that starts the real MCP server")
    args = parser.parse_args(argv)

    rules, log = load_policy(args.policy), AuditLog(args.log)
    server = subprocess.Popen(args.server, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    lock = threading.Lock()  # two threads write to the client

    def send(data: bytes) -> None:
        with lock:
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()

    def pump_server() -> None:
        for line in server.stdout:
            send(line)

    reader = threading.Thread(target=pump_server)
    reader.start()
    for line in sys.stdin.buffer:
        to_server, to_client = check(line, rules, log)
        if to_server:
            server.stdin.write(to_server)
            server.stdin.flush()
        if to_client:
            send(to_client)
    server.stdin.close()
    reader.join()
    return server.wait()


if __name__ == "__main__":
    raise SystemExit(main())
