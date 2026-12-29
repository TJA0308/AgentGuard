"""Each test here fails if one particular bug is planted: behaviour the other tests did not pin down."""

import json
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient

from agentguard import web
from agentguard.approvals import Approver, Store
from agentguard.audit import AuditLog
from agentguard.policy import Rule, decide, load_policy
from agentguard.proxy import check, needs_human
from agentguard.web import create_app

ROOT = Path(__file__).parent.parent


def test_unknown_effect_is_refused_at_load(tmp_path):
    path = tmp_path / "p.yaml"
    path.write_text("rules:\n  - {tool: x, effect: alow}\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_policy(path)


def test_backslashes_do_not_dodge_a_path_rule():
    rules = [Rule("read", "deny", {"path": "^private/"}, "private"), Rule("read", "allow", {"path": ""})]
    assert decide(rules, "read", {"path": "private\\a.txt"}).effect == "deny"


def test_allow_rules_are_case_sensitive():
    rules = [Rule("read_file", "allow", {"path": "^src/"})]
    assert decide(rules, "read_file", {"path": "SRC/a.py"}).effect == "deny"
    assert decide(rules, "READ_FILE", {"path": "src/a.py"}).effect == "deny"


def test_a_list_is_allowed_only_if_every_path_is():
    rules = [Rule("read", "allow", {"paths": "^src/"})]
    assert decide(rules, "read", {"paths": ["src/a", "src/b"]}).effect == "allow"
    assert decide(rules, "read", {"paths": ["src/a", "other/b"]}).effect == "deny"
    assert decide(rules, "read", {"paths": []}).effect == "deny"


@pytest.mark.parametrize("message", [
    {"id": 1},  # neither a request nor an answer
    {"id": 1, "method": ["ping"]},
    {"id": 1, "method": "notifications/initialized"},  # a notification never has an id
])
def test_odd_messages_are_not_forwarded(tmp_path, message):
    assert check(json.dumps(message).encode(), [], AuditLog(tmp_path / "log"))[0] is None


def test_refused_notification_gets_no_reply(tmp_path):
    assert check(b'{"method":"resources/read"}', [], AuditLog(tmp_path / "log")) == (None, None)


def test_arguments_must_be_an_object(tmp_path):
    line = b'{"id":1,"method":"tools/call","params":{"name":"t","arguments":["a"]}}'
    assert check(line, [Rule("t", "allow", also=("a",))], AuditLog(tmp_path / "log"))[0] is None


def test_nobody_is_asked_about_a_call_without_an_id(tmp_path):
    asked = []
    line = b'{"method":"tools/call","params":{"name":"t"}}'
    result = check(line, [Rule("t", "ask")], AuditLog(tmp_path / "log"), approve=lambda *a: asked.append(a))
    assert result == (None, None) and asked == []
    record = json.loads((tmp_path / "log").read_text(encoding="utf-8"))
    assert (record["tool"], record["effect"]) == ("t", "ask")  # logged as what it was, not as a crash


def test_bad_message_does_not_count_as_waiting_for_a_human():
    assert needs_human({}, []) is False


def test_expired_request_is_not_offered_for_approval(tmp_path):
    store = Store(tmp_path / "a.db")
    store.add("t", {}, -1)
    assert store.pending() == []


@pytest.mark.parametrize("stop", [lambda a: a.cancel(7), lambda a: a.closed.set()])
def test_abandoned_call_stops_waiting_at_once(tmp_path, stop):
    approver = Approver(Store(tmp_path / "a.db"), timeout=30, poll=0.02)
    stop(approver)
    started = time.monotonic()
    assert approver("t", {}, 7) is False
    assert time.monotonic() - started < 10


def test_approval_that_arrives_with_a_cancellation_does_not_run(tmp_path):
    class CancelledWhileApproving(Store):
        def status(self, request_id):
            approver.cancel(7)
            return "approved"

    approver = Approver(CancelledWhileApproving(tmp_path / "a.db"), timeout=5)
    assert approver("t", {}, 7) is False


def test_page_refuses_an_unknown_verdict(tmp_path):
    store = Store(tmp_path / "a.db")
    row = store.add("t", {}, 30)
    client = TestClient(create_app(store))
    token = client.get("/").text.split('name="token" value="')[1].split('"')[0]
    reply = client.post("/decide", data={"row": row, "verdict": "maybe", "token": token})
    assert reply.status_code == 400 and store.status(row) == "pending"


def test_page_listens_on_this_computer_only(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, **options: seen.update(options))
    monkeypatch.setattr(sys, "argv", ["web", "--approvals", str(tmp_path / "a.db")])
    web.main()
    assert seen["host"] == "127.0.0.1"


@contextmanager
def proxy_with_a_waiting_call(tmp_path):
    """A running proxy holding one `npm publish` call for a human who has not answered."""
    db = tmp_path / "a.db"
    command = [sys.executable, "-m", "agentguard.proxy", "--policy", "policy.yaml", "--approvals", str(db)]
    command += ["--timeout", "120", "--log", str(tmp_path / "log"), "--", sys.executable, "demo/server.py"]
    proxy = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=ROOT)
    watchdog = threading.Timer(20, proxy.kill)  # a broken proxy must fail the test, not hang it
    watchdog.start()
    try:
        params = {"name": "run_shell", "arguments": {"command": "npm publish"}}
        send(proxy, {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params})
        store = Store(db)
        while not store.pending():
            assert proxy.poll() is None, "proxy stopped before asking"
            time.sleep(0.02)
        yield proxy, store
    finally:
        watchdog.cancel()
        proxy.kill()
        proxy.wait()


def send(proxy, message):
    proxy.stdin.write((json.dumps(message) + "\n").encode())
    proxy.stdin.flush()


def test_a_waiting_call_does_not_hold_up_other_messages(tmp_path):
    with proxy_with_a_waiting_call(tmp_path) as (proxy, _):
        send(proxy, {"jsonrpc": "2.0", "id": 2, "method": "ping"})
        assert json.loads(proxy.stdout.readline())["id"] == 2


def test_client_can_cancel_a_waiting_call(tmp_path):
    with proxy_with_a_waiting_call(tmp_path) as (proxy, _):
        send(proxy, {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}})
        reply = json.loads(proxy.stdout.readline())
        assert reply["id"] == 1 and reply["result"]["isError"]


def test_closing_the_client_drops_a_waiting_call(tmp_path):
    with proxy_with_a_waiting_call(tmp_path) as (proxy, store):
        proxy.stdin.close()
        assert proxy.wait(timeout=10) == 0
        assert store.history()[0][2] == "expired"
