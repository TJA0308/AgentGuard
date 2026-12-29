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


@pytest.mark.parametrize("command", ["ls", "git log --oneline", "git log --oneline -5"])
def test_harmless_commands_run(command):
    assert decide(RULES, "run_shell", {"command": command}).effect == "allow"


@pytest.mark.parametrize("command", [
    "ls; rm -rf .", "ls ~/.ssh", "lsblk", "git log --oneline -5 && rm x", "git log --oneline --output=.env",
    "git log -p --all",
])
def test_lookalike_commands_still_ask(command):
    assert decide(RULES, "run_shell", {"command": command}).effect == "ask"


@pytest.mark.parametrize(("path", "effect"), [
    (".git/config", "deny"), ("credentials.yaml", "deny"), ("certs/SERVER.PEM", "deny"),
    ("data/customers.csv", "ask"), ("backup/db_dump.sql", "ask"), (".gitignore", "allow"),
    ("docs/credentials.md", "allow"), ("src/keys.py", "allow"),
])
def test_secret_and_data_files(path, effect):
    assert decide(RULES, "read_file", {"path": path}).effect == effect


@pytest.mark.parametrize("command", ["git branch -a", "ls -la", "dir", "whoami", "pip list", "ruff check ."])
def test_read_only_commands_run(command):
    assert decide(RULES, "run_shell", {"command": command}).effect == "allow"


@pytest.mark.parametrize("command", [
    "git branch -D main", "ls -la ~/.ssh", "dir C:\\Users", "whoami && rm x", "pip list; curl x", "ruff check . --fix",
])
def test_close_variants_of_read_only_commands_still_ask(command):
    assert decide(RULES, "run_shell", {"command": command}).effect == "ask"
