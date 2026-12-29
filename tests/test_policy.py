"""Rule matching: order, globs, conditions and the default."""

from agentguard.policy import Rule, decide

RULES = [
    Rule("read_*", "deny", {"path": r"\.env$"}),
    Rule("read_*", "allow", also=("path",)),
    Rule("run_shell", "ask"),
]


def test_unknown_tool_is_denied():
    assert decide(RULES, "drop_database", {}).effect == "deny"


def test_glob_matches_tool_name():
    assert decide(RULES, "read_file", {"path": "a.py"}).effect == "allow"


def test_deny_applies_to_the_matching_path():
    assert decide(RULES, "read_file", {"path": "config/.env"}).effect == "deny"


def test_rule_with_condition_skips_when_argument_missing():
    assert decide(RULES, "read_file", {}).effect == "allow"


def test_ask():
    assert decide(RULES, "run_shell", {"command": "ls"}).effect == "ask"


def test_non_string_argument_does_not_crash():
    assert decide(RULES, "read_file", {"path": 5}).effect in {"allow", "deny"}


def test_deny_wins_even_when_listed_after_allow():
    rules = [Rule("read_*", "allow", {"path": ""}), Rule("read_*", "deny", {"path": r"\.env$"})]
    assert decide(rules, "read_file", {"path": ".env"}).effect == "deny"
