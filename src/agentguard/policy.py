"""Policy: rules loaded from YAML, and the function that applies them."""

import posixpath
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


PATH_ARGUMENTS = ("path", "paths", "source", "destination")


def _clean_path(value) -> str:
    """One spelling per file: forward slashes, no "a/../", no trailing dots or spaces (Windows drops them)."""
    return posixpath.normpath(str(value).replace("\\", "/")).rstrip(". ")


def _matches(rule: Rule, name: str, pattern: str, value) -> bool:
    if name not in PATH_ARGUMENTS:
        return re.search(pattern, str(value)) is not None
    values = value if isinstance(value, list) else [value]
    # Deny and ask fire if any path matches, ignoring letter case. Allow needs every path to match exactly.
    flags = 0 if rule.effect == "allow" else re.IGNORECASE
    found = [re.search(pattern, _clean_path(v), flags) is not None for v in values]
    return bool(found) and (all(found) if rule.effect == "allow" else any(found))


def decide(rules: list[Rule], tool: str, arguments: dict) -> Decision:
    for rule in rules:
        if not fnmatchcase(tool, rule.tool):
            continue
        if all(name in arguments and _matches(rule, name, pattern, arguments[name])
               for name, pattern in rule.when.items()):
            return Decision(rule.effect, rule.reason)
    return Decision("deny", "no rule matched")
