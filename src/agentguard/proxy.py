"""stdio proxy: python -m agentguard.proxy --policy policy.yaml -- <server command>

MCP over stdio is one JSON-RPC message per line. tools/call is checked against the policy. Other requests
are refused unless the protocol needs them.
"""

import argparse
import json
import shutil
import subprocess
import sys
import threading

from .approvals import Approver, Store
from .audit import AuditLog
from .policy import decide, load_policy

# Requests that pass without a rule. None of them returns file or prompt contents, or runs a tool.
PROTOCOL_METHODS = {"initialize", "ping", "tools/list", "resources/list", "resources/templates/list",
                    "prompts/list", "logging/setLevel"}


def is_protocol(msg: dict) -> bool:
    if "method" not in msg:  # the client answering a request from the server
        return "id" in msg and ("result" in msg or "error" in msg)
    method = msg["method"]
    if not isinstance(method, str):
        return False
    if method.startswith("notifications/"):
        return "id" not in msg
    return method in PROTOCOL_METHODS


def check(line: bytes, rules, log, decider=decide, approve=None) -> tuple[bytes | None, bytes | None]:
    """Handle one client message. Returns (to_server, to_client); either may be None."""
    try:
        msg = json.loads(line)
        # Forward our own serialization, so the server sees exactly what was checked.
        forward = _encode(msg)
    except (ValueError, RecursionError):  # RecursionError: nested too deeply to read
        return None, _error(None, -32700, "AgentGuard: invalid JSON")
    if not isinstance(msg, dict):
        return None, _error(None, -32600, "AgentGuard: batches are not supported")

    if msg.get("method") != "tools/call":
        if is_protocol(msg):
            return forward, None
        log.append(str(msg.get("method")), {}, "deny", "only tool calls and protocol messages pass")
        if "id" not in msg:
            return None, None
        return None, _error(msg["id"], -32601, "AgentGuard: this kind of request is not allowed")

    try:
        params = msg["params"]
        tool, arguments = params["name"], params.get("arguments") or {}
        if not isinstance(tool, str) or not isinstance(arguments, dict):
            raise TypeError("malformed tool call")
        decision = decider(rules, tool, arguments)
        effect, reason = decision.effect, decision.reason
        if effect == "ask" and approve and "id" in msg:
            effect = "ask-approved" if approve(tool, arguments, msg["id"]) else "ask-denied"
    except Exception as exc:  # fail closed: any error blocks the call
        tool, arguments, effect, reason = "?", {}, "deny", f"policy check failed: {exc}"

    log.append(tool, arguments, effect, reason)
    if effect in ("allow", "ask-approved"):
        return forward, None
    if "id" not in msg:  # a notification gets no reply
        return None, None
    text = f"AgentGuard blocked this call ({effect}): {reason}"
    result = {"content": [{"type": "text", "text": text}], "isError": True}
    return None, _encode({"jsonrpc": "2.0", "id": msg["id"], "result": result})


def needs_human(msg, rules) -> bool:
    """True if this message would wait for a person, so it must not hold up other messages."""
    try:
        params = msg["params"]
        arguments = params.get("arguments") or {}
        return msg["method"] == "tools/call" and decide(rules, params["name"], arguments).effect == "ask"
    except Exception:  # check() handles bad messages and fails closed
        return False


def failure_reply(line: bytes) -> bytes | None:
    """The answer to a request that could not be handled. None if nobody is waiting for one."""
    try:
        msg = json.loads(line)
        if "method" in msg and "id" in msg:
            return _error(msg["id"], -32603, "AgentGuard: could not handle this request, so it was blocked")
    except (ValueError, RecursionError, TypeError):
        pass
    return None


def _encode(msg: dict) -> bytes:
    return (json.dumps(msg) + "\n").encode()


def _error(msg_id, code: int, message: str) -> bytes:
    return _encode({"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--policy", required=True)
    parser.add_argument("--log", default="audit.jsonl")
    parser.add_argument("--approvals", help="SQLite file shared with the approval page; without it, ask blocks")
    parser.add_argument("--timeout", type=float, default=60, help="seconds to wait for a human")
    parser.add_argument("server", nargs="+", help="command that starts the real MCP server")
    args = parser.parse_args(argv)

    rules, log = load_policy(args.policy), AuditLog(args.log)
    # Windows only finds npx.cmd and friends if the full path is looked up first.
    command = [shutil.which(args.server[0]) or args.server[0], *args.server[1:]]
    server = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    approve = Approver(Store(args.approvals), args.timeout) if args.approvals else None
    lock = threading.Lock()  # several threads write to the client
    server_lock = threading.Lock()  # and to the server

    def send(data: bytes) -> None:
        with lock:
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()

    def pump_server() -> None:
        for line in server.stdout:
            send(line)

    def handle(line: bytes) -> None:
        try:
            to_server, to_client = check(line, rules, log, approve=approve)
            if to_server:
                with server_lock:
                    server.stdin.write(to_server)
                    server.stdin.flush()
        except Exception as exc:  # e.g. the log cannot be written: say so instead of leaving the client waiting
            print(f"AgentGuard: {exc}", file=sys.stderr)
            to_client = failure_reply(line)
        if to_client:
            send(to_client)

    reader = threading.Thread(target=pump_server)
    reader.start()
    waiting = []
    for line in sys.stdin.buffer:
        try:
            msg = json.loads(line)
        except (ValueError, RecursionError):
            msg = None
        if approve and isinstance(msg, dict):
            if msg.get("method") == "notifications/cancelled":
                params = msg.get("params")
                call_id = params.get("requestId") if isinstance(params, dict) else None
                if isinstance(call_id, (str, int)):
                    approve.cancel(call_id)
            if needs_human(msg, rules):
                waiting.append(threading.Thread(target=handle, args=(line,)))
                waiting[-1].start()
                continue
        handle(line)

    if approve:
        approve.closed.set()  # the client is gone, so nothing pending may run
    for thread in waiting:
        thread.join()
    server.stdin.close()
    reader.join()
    return server.wait()


if __name__ == "__main__":
    raise SystemExit(main())
