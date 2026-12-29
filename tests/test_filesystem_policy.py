from pathlib import Path

import pytest

from agentguard.policy import decide, load_policy

RULES = load_policy(Path(__file__).resolve().parents[1] / "policy.filesystem.yaml")


@pytest.mark.parametrize(("tool", "arguments", "effect"), [
    ("read_text_file", {"path": "notes.txt"}, "allow"),
    ("read_text_file", {"path": "app/.env"}, "deny"),
    ("read_multiple_files", {"paths": ["notes.txt", ".env"]}, "deny"),
    ("write_file", {"path": "notes.txt", "content": "x"}, "ask"),
    ("delete_file", {"path": "notes.txt"}, "deny"),
    ("some_new_tool", {}, "deny"),
])
def test_filesystem_rules(tool, arguments, effect):
    assert decide(RULES, tool, arguments).effect == effect


@pytest.mark.parametrize("paths", [["data.csv", ".env"], [".env", "data.csv"], ["notes.db", "server.pem"]])
def test_a_secret_is_denied_even_beside_a_file_that_only_needs_approval(paths):
    assert decide(RULES, "read_multiple_files", {"paths": paths}).effect == "deny"
