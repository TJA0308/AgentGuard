"""Common secret files are denied, and `git diff` waits for a person because it prints file contents."""

import pytest

from agentguard.policy import decide, load_policy

POLICIES = ["policy.yaml", "policy.filesystem.yaml"]


@pytest.mark.parametrize("policy", POLICIES)
@pytest.mark.parametrize("path", [
    "config/secrets.toml", "secret.yaml", "secrets.json", "service-account.json", "gcp/service_account-prod.json",
    "terraform.tfstate", "infra/terraform.tfstate.backup", ".kube/config", "home/.docker/config.json",
])
def test_secret_file_is_denied(policy, path):
    assert decide(load_policy(policy), "read_file", {"path": path}).effect == "deny"


@pytest.mark.parametrize("policy", POLICIES)
@pytest.mark.parametrize("path", ["src/secrets.py", "docs/secrets.md", "docker/config.json", "account.json"])
def test_lookalikes_are_readable(policy, path):
    assert decide(load_policy(policy), "read_file", {"path": path}).effect == "allow"


def test_git_diff_needs_approval():
    assert decide(load_policy("policy.yaml"), "run_shell", {"command": "git diff"}).effect == "ask"
