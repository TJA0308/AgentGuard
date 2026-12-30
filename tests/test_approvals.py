import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from fastapi.testclient import TestClient

from agentguard.approvals import Approver, Store
from agentguard.audit import AuditLog
from agentguard.policy import Rule
from agentguard.proxy import check
from agentguard.web import create_app

ROOT = Path(__file__).parent.parent


def wait_for_pending(store):
    deadline = time.monotonic() + 15
    while not (rows := store.pending()):
        assert time.monotonic() < deadline, "nothing became pending"
        time.sleep(0.02)
    return rows[0]


def ask(approver):
    """Start a waiting call in the background; returns (thread, result list)."""
    result = []
    thread = threading.Thread(target=lambda: result.append(approver("run_shell", {"command": "ls"}, 7)))
    thread.start()
    return thread, result


def test_human_answer_decides_and_first_answer_wins(tmp_path):
    store = Store(tmp_path / "a.db")
    for verdict in ("approved", "denied"):
        thread, result = ask(Approver(store, timeout=10, poll=0.02))
        row = wait_for_pending(store)[0]
        assert store.resolve(row, verdict)
        assert not store.resolve(row, "approved")
        thread.join()
        assert result == [verdict == "approved"]


def test_no_answer_means_no(tmp_path):
    store = Store(tmp_path / "a.db")
    assert Approver(store, timeout=0.1, poll=0.02)("x", {}, 1) is False
    assert store.history()[0][2] == "expired" and store.pending() == []


def test_cancel_and_shutdown_mean_no(tmp_path):
    store = Store(tmp_path / "a.db")
    for stop in (lambda a: a.cancel(7), lambda a: a.closed.set()):
        approver = Approver(store, timeout=10, poll=0.02)
        thread, result = ask(approver)
        wait_for_pending(store)
        stop(approver)
        thread.join()
        assert result == [False]


def test_proxy_forwards_only_after_approval(tmp_path):
    line = b'{"id":1,"method":"tools/call","params":{"name":"run_shell","arguments":{}}}'
    log = AuditLog(tmp_path / "log")
    rules = [Rule("run_shell", "ask")]
    assert check(line, rules, log, approve=lambda *_: True)[0] is not None
    assert check(line, rules, log, approve=lambda *_: False)[0] is None

    def broken(*_):
        raise OSError("database gone")

    assert check(line, rules, log, approve=broken)[0] is None


def test_page_escapes_input_and_requires_token(tmp_path):
    store = Store(tmp_path / "a.db")
    row = store.add("<script>", {"command": "<img>"}, 30)
    client = TestClient(create_app(store))
    page = client.get("/").text
    assert "<script>" not in page and "<img>" not in page
    form = {"row": row, "verdict": "approved"}
    assert client.post("/decide", data={**form, "token": "guess"}).status_code == 403
    assert store.status(row) == "pending"
    token = re.search(r'name="token" value="([^"]+)"', page).group(1)
    client.post("/decide", data={**form, "token": token})
    assert store.status(row) == "approved"
    assert client.get("/", headers={"host": "evil.example"}).status_code == 400


def test_page_cannot_be_framed(tmp_path):
    headers = TestClient(create_app(Store(tmp_path / "a.db"))).get("/").headers
    assert headers["x-frame-options"] == "DENY"
    assert headers["content-security-policy"] == "frame-ancestors 'none'"


def test_end_to_end_approval(tmp_path):
    db = tmp_path / "a.db"
    command = [sys.executable, "-m", "agentguard.proxy", "--policy", "policy.yaml", "--approvals", str(db)]
    command += ["--log", str(tmp_path / "log"), "--", sys.executable, "demo/server.py"]
    proxy = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=ROOT)
    try:
        call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call"}
        call["params"] = {"name": "run_shell", "arguments": {"command": "npm publish"}}
        proxy.stdin.write((json.dumps(call) + "\n").encode())
        proxy.stdin.flush()
        store = Store(db)
        store.resolve(wait_for_pending(store)[0], "approved")
        assert "(pretend) ran run_shell" in proxy.stdout.readline().decode()
    finally:
        proxy.stdin.close()
        proxy.wait(timeout=30)
