"""Loads rules and turns a failed Command into ranked CorrectedCommands."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, List

from .conf import config_dir, settings
from .types import Command, CorrectedCommand, Rule

BUILTIN_RULES_DIR = Path(__file__).parent / "rules"


def _rule_paths() -> Iterable[Path]:
    yield from sorted(BUILTIN_RULES_DIR.glob("*.py"))
    user_dir = config_dir() / "rules"
    if user_dir.is_dir():
        yield from sorted(user_dir.glob("*.py"))


def is_enabled(rule: Rule) -> bool:
    if rule.name in settings.exclude_rules:
        return False
    if rule.name in settings.rules:
        return True
    return "ALL" in settings.rules and rule.enabled_by_default


def get_rules() -> List[Rule]:
    rules = {}
    for path in _rule_paths():
        if path.name.startswith("_"):
            continue
        try:
            rule = Rule.from_path(path)
        except Exception as exc:  # a broken user rule must not take the tool down
            if settings.debug:
                import sys
                print(f"[oops debug] can't load rule {path}: {exc!r}", file=sys.stderr)
            continue
        if rule is None:
            continue
        if rule.name in settings.priority:
            rule.priority = int(settings.priority[rule.name])
        rules[rule.name] = rule  # user rules override built-ins with the same name
    return sorted((r for r in rules.values() if is_enabled(r)), key=lambda r: r.priority)


def needs_output(rules: Iterable[Rule], shell: str) -> bool:
    return any(r.requires_output and r.supports(shell) for r in rules)


def get_corrected_commands(command: Command, rules: List[Rule] | None = None) -> List[CorrectedCommand]:
    rules = get_rules() if rules is None else rules
    best = {}
    for rule in rules:
        if not rule.is_match(command):
            continue
        for corrected in rule.get_corrected_commands(command):
            prev = best.get(corrected.script)
            if prev is None or corrected.priority < prev.priority:
                best[corrected.script] = corrected
    return sorted(best.values(), key=lambda c: c.priority)
