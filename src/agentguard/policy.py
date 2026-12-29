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
    also: tuple[str, ...] = ()  # extra arguments an allow rule accepts without checking them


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
    parts = posixpath.normpath(str(value).replace("\\", "/")).split("/")
    return "/".join(part if part in (".", "..") else part.rstrip(". ") for part in parts)


def _matches(rule: Rule, name: str, pattern: str, value) -> bool:
    allow = rule.effect == "allow"
    values = value if name == "paths" and isinstance(value, list) else [value]
    if allow and not all(isinstance(v, str) for v in values):
        return False  # never allow a value of an unexpected type
    is_path = name in PATH_ARGUMENTS
    values = [_clean_path(v) if is_path else str(v) for v in values]
    # Deny and ask fire if any value matches, ignoring letter case for paths. Allow needs all of them, exactly.
    flags = re.IGNORECASE if is_path and not allow else 0
    found = [re.search(pattern, v, flags) is not None for v in values]
    return bool(found) and (all(found) if allow else any(found))


def decide(rules: list[Rule], tool: str, arguments: dict) -> Decision:
    # Deny rules are checked first, so rule order can never turn a denial into an approval.
    for rule in sorted(rules, key=lambda r: r.effect != "deny"):
        if not fnmatchcase(tool, rule.tool):
            continue
        # An allow rule covers only the arguments it names: an unexpected one could change what the call does.
        if rule.effect == "allow" and not set(arguments) <= {*rule.when, *rule.also}:
            continue
        if all(name in arguments and _matches(rule, name, pattern, arguments[name])
               for name, pattern in rule.when.items()):
            return Decision(rule.effect, rule.reason)
    return Decision("deny", "no rule matched")
