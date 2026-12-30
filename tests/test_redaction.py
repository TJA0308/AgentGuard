"""The audit log must not become a second copy of the secrets. Fake keys are built here in pieces on purpose."""

import json

import pytest

from agentguard.audit import AuditLog

SECRETS = {
    "github token": "ghp_" + "a1" * 18,
    "aws key id": "AKIA" + "ABCD1234" * 2,
    "api key": "sk-" + "abc123" * 5,
    "bearer header": "Bearer " + "xyz789" * 4,
    "private key": "-----BEGIN RSA PRIVATE" + " KEY-----\nMIIEow\n-----END RSA PRIVATE KEY-----",
}


def logged(tmp_path, arguments, reason="r"):
    AuditLog(tmp_path / "log").append("t", arguments, "deny", reason)
    return json.loads((tmp_path / "log").read_text(encoding="utf-8"))


@pytest.mark.parametrize("secret", SECRETS.values(), ids=SECRETS.keys())
def test_secret_values_are_hidden_wherever_they_sit(tmp_path, secret):
    record = logged(tmp_path, {"content": f"before {secret}", "paths": [{"x": secret}]}, reason=f"bad {secret}")
    text = json.dumps(record)
    assert secret.split()[-1] not in text and "MIIEow" not in text
    assert record["arguments"]["content"].startswith("before ")


@pytest.mark.parametrize("name", ["password", "API_KEY", "client_secret", "Authorization", "access_token"])
def test_values_under_secret_names_are_hidden(tmp_path, name):
    assert logged(tmp_path, {name: "hunter2"})["arguments"][name] == "[redacted]"


@pytest.mark.parametrize("command", [
    "PASSWORD=hunter2 ./run.sh", "deploy --token: hunter2", "git clone https://bob:hunter2@example.com/r.git",
])
def test_secrets_inside_a_command_are_hidden(tmp_path, command):
    assert "hunter2" not in logged(tmp_path, {"command": command})["arguments"]["command"]


def test_ordinary_arguments_are_left_alone(tmp_path):
    arguments = {"path": "config/secrets.toml", "command": "git log --oneline", "head": 5, "flags": [True, None]}
    assert logged(tmp_path, arguments)["arguments"] == arguments


def test_very_deep_arguments_are_cut_off_instead_of_crashing(tmp_path):
    arguments = {}
    for _ in range(5000):
        arguments = {"a": arguments}
    assert "too deep" in json.dumps(logged(tmp_path, arguments))
