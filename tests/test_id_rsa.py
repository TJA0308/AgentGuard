"""SSH private keys are secrets wherever they are, not only under .ssh/. Public keys are not."""

import pytest

from agentguard.policy import decide, load_policy

POLICIES = ["policy.yaml", "policy.filesystem.yaml"]


@pytest.mark.parametrize("policy", POLICIES)
@pytest.mark.parametrize("path", ["id_rsa", "keys/id_ed25519", "ID_ECDSA", "backup/id_dsa.bak"])
def test_private_key_is_denied(policy, path):
    assert decide(load_policy(policy), "read_file", {"path": path}).effect == "deny"


@pytest.mark.parametrize("policy", POLICIES)
@pytest.mark.parametrize("path", ["id_rsa.pub", "src/valid_rsa.py"])
def test_public_key_and_lookalikes_are_readable(policy, path):
    assert decide(load_policy(policy), "read_file", {"path": path}).effect == "allow"
