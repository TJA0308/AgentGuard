import json
import subprocess
import sys
from pathlib import Path

from agentguard.audit import AuditLog
from agentguard.policy import Decision
from agentguard.proxy import check

ROOT = Path(__file__).resolve().parent.parent


def call(effect, tmp_path, msg_id=1):
    log = AuditLog(tmp_path / "audit.jsonl")
    msg = {"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "x", "arguments": {}}}
    if msg_id is not None:
        msg["id"] = msg_id
    return check(json.dumps(msg).encode(), [], log, lambda *_: Decision(effect, "test"))


def test_allowed_call_is_forwarded(tmp_path):
    to_server, to_client = call("allow", tmp_path)
    assert json.loads(to_server)["params"]["name"] == "x" and to_client is None


def test_denied_call_never_reaches_server(tmp_path):
    for effect in ("deny", "ask"):
        to_server, to_client = call(effect, tmp_path)
        assert to_server is None and json.loads(to_client)["result"]["isError"]


def test_denied_notification_is_dropped(tmp_path):
    assert call("deny", tmp_path, msg_id=None) == (None, None)


def test_crashing_policy_fails_closed(tmp_path):
    def boom(*_):
        raise RuntimeError("bug")

    line = b'{"id":1,"method":"tools/call","params":{"name":"x"}}'
    assert check(line, [], AuditLog(tmp_path / "a"), boom)[0] is None


def test_bad_input_is_not_forwarded(tmp_path):
    for line in (b"not json", b"[]"):
        assert check(line, [], AuditLog(tmp_path / "a"))[0] is None


def test_duplicate_keys_cannot_smuggle_a_method(tmp_path):
    line = b'{"id":1,"method":"tools/call","method":"ping"}'
    to_server, _ = check(line, [], AuditLog(tmp_path / "a"))
    assert to_server.count(b'"method"') == 1


def test_deeply_nested_input_is_refused(tmp_path):
    to_server, to_client = check(b"[" * 200_000, [], AuditLog(tmp_path / "a"))
    assert to_server is None and json.loads(to_client)["error"]["code"] == -32700


def test_unwritable_log_still_answers_and_blocks(tmp_path):
    command = [sys.executable, "-m", "agentguard.proxy", "--policy", "policy.yaml"]
    command += ["--log", str(tmp_path), "--", sys.executable, "demo/server.py"]  # a folder, not a file
    call = {"jsonrpc": "2.0", "id": 7, "method": "tools/call"}
    call["params"] = {"name": "run_shell", "arguments": {"command": "ls"}}
    done = subprocess.run(command, input=(json.dumps(call) + "\n").encode(), capture_output=True, cwd=ROOT,
                          timeout=30)
    reply = json.loads(done.stdout)
    assert reply["id"] == 7 and reply["error"]["code"] == -32603
