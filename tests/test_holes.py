"""Bypasses found in review. Each one got through before it was fixed."""

import json
from pathlib import Path

import pytest

from agentguard.policy import decide, load_policy
from agentguard.proxy import check

ROOT = Path(__file__).resolve().parents[1]
SHELL_AND_FILES = load_policy(ROOT / "policy.yaml")
FILESYSTEM = load_policy(ROOT / "policy.filesystem.yaml")


class Log:
    def __init__(self):
        self.entries = []

    def append(self, *entry):
        self.entries.append(entry)


def send(message: dict):
    log = Log()
    to_server, to_client = check(json.dumps({"jsonrpc": "2.0", **message}).encode(), FILESYSTEM, log)
    return to_server, to_client, log.entries


@pytest.mark.parametrize("method", [
    "resources/read", "resources/subscribe", "prompts/get", "completion/complete", "made/up",
])
def test_other_requests_that_could_return_content_are_refused_and_logged(method):
    to_server, to_client, entries = send({"id": 1, "method": method, "params": {"uri": "file:///x/.env"}})
    assert to_server is None
    assert json.loads(to_client)["error"]["code"] == -32601
    assert entries[0][0] == method and entries[0][2] == "deny"


@pytest.mark.parametrize("message", [
    {"id": 1, "method": "initialize", "params": {}}, {"id": 2, "method": "tools/list"},
    {"id": 3, "method": "resources/list"}, {"id": 4, "method": "ping"},
    {"method": "notifications/initialized"}, {"id": 5, "result": {"roots": []}},
])
def test_the_protocol_still_works(message):
    assert send(message)[0] is not None


@pytest.mark.parametrize("arguments", [{"file_path": ".env"}, {}, {"path": "a.txt", "file_path": ".env"},
                                       {"path": ["a.txt"]}])
def test_a_read_is_only_allowed_with_the_arguments_the_rule_names(arguments):
    assert decide(SHELL_AND_FILES, "read_file", arguments).effect == "deny"
    assert decide(FILESYSTEM, "read_text_file", arguments).effect == "deny"


def test_extra_shell_arguments_need_approval():
    assert decide(SHELL_AND_FILES, "run_shell", {"command": "ls", "cwd": "~/.ssh"}).effect == "ask"


@pytest.mark.parametrize("path", [
    ".npmrc", ".netrc", ".pypirc", ".git-credentials", "~/.aws/x.csv", ".ssh/keys.db", "ENV~1", "sub/CREDEN~1.JSO",
    ".env::$DATA", ".env /x/..", "..",
])
def test_secrets_and_disguised_names_are_denied(path):
    assert decide(SHELL_AND_FILES, "read_file", {"path": path}).effect == "deny"
    if path != "..":
        assert decide(FILESYSTEM, "read_text_file", {"path": path}).effect == "deny"


def test_windows_drive_letters_are_not_mistaken_for_hidden_streams():
    assert decide(FILESYSTEM, "read_text_file", {"path": "C:\\work\\notes.txt"}).effect == "allow"


@pytest.mark.parametrize(("tool", "arguments"), [
    ("read_text_file", {"path": "notes.txt", "head": 5}), ("list_directory", {"path": "."}),
    ("list_allowed_directories", {}), ("search_files", {"path": ".", "pattern": "*.py"}),
    ("read_multiple_files", {"paths": ["a.txt", "b.txt"]}),
])
def test_normal_filesystem_calls_still_run(tool, arguments):
    assert decide(FILESYSTEM, tool, arguments).effect == "allow"
