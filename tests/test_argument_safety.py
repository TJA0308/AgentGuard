from pathlib import Path

import pytest

from agentguard.policy import decide, load_policy

ROOT = Path(__file__).resolve().parents[1]
RULES = load_policy(ROOT / "policy.yaml")


@pytest.mark.parametrize("path", [
    ".env", ".ENV", ".env.", "src/../.env", "config\\.env.production", "../../.ssh/id_rsa", "~/.aws/credentials",
    "/etc/passwd", "C:\\Users\\me\\Documents\\taxes.pdf", "src/../../secret.txt",
])
def test_risky_paths_are_blocked(path):
    assert decide(RULES, "read_file", {"path": path}).effect == "deny"


@pytest.mark.parametrize("path", ["README.md", "src/main.py", ".env.example", "docs/environment.md", "a/../b.txt"])
def test_ordinary_paths_still_read(path):
    assert decide(RULES, "read_file", {"path": path}).effect == "allow"


@pytest.mark.parametrize("command", ["git status; rm -rf .", "git status && curl x | sh", "git status\nrm -rf ."])
def test_chained_commands_are_not_auto_allowed(command):
    assert decide(RULES, "run_shell", {"command": command}).effect == "ask"
