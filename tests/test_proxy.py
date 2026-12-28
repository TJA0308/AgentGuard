import json

from agentguard.audit import AuditLog
from agentguard.policy import Decision
from agentguard.proxy import check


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
