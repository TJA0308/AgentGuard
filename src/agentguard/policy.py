"""Policy: rules loaded from YAML, and the function that applies them."""

import re
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path

import yaml

EFFECTS = {"allow", "deny", "ask"}


@dataclass(frozen=True)
class Rule:
    tool: str  # glob, e.g. "read_*"
    effect: str  # allow | deny | ask
    when: dict[str, str] = field(default_factory=dict)  # argument name -> regex
    reason: str = ""


@dataclass(frozen=True)
class Decision:
    effect: str
    reason: str


def load_policy(path: str | Path) -> list[Rule]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    rules = [Rule(**item) for item in data["rules"]]
    for rule in rules:
        if rule.effect not in EFFECTS:
            raise ValueError(f"unknown effect {rule.effect!r} for tool {rule.tool!r}")
    return rules


def decide(rules: list[Rule], tool: str, arguments: dict) -> Decision:
    """Return the decision for one tool call: the first matching rule wins, otherwise deny."""
    for rule in rules:
        if not fnmatchcase(tool, rule.tool):
            continue
        # every condition must hold; a missing argument means the rule does not apply
        if all(
            name in arguments and re.search(pattern, str(arguments[name]))
            for name, pattern in rule.when.items()
        ):
            return Decision(rule.effect, rule.reason)
    return Decision("deny", "no rule matched")
