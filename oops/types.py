"""Core data types: Command, Rule, CorrectedCommand."""
from __future__ import annotations

import importlib.util
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, List, Optional

from .utils import split_command

DEFAULT_PRIORITY = 1000

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07")


def strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text or "")


@dataclass
class Command:
    """A command the user ran, plus what it printed (stdout + stderr)."""

    script: str
    output: str = ""
    shell: str = "powershell"  # "powershell" | "cmd"

    def __post_init__(self) -> None:
        self.script = self.script.strip()
        self.output = strip_ansi(self.output)
        self._parts: Optional[List[str]] = None

    @property
    def script_parts(self) -> List[str]:
        if self._parts is None:
            self._parts = split_command(self.script)
        return self._parts

    @property
    def name(self) -> str:
        """First word, lower-cased, without a directory or .exe suffix."""
        if not self.script_parts:
            return ""
        first = self.script_parts[0].strip("\"'").replace("/", "\\")
        first = first.rsplit("\\", 1)[-1].lower()
        for ext in (".exe", ".cmd", ".bat", ".com"):
            if first.endswith(ext):
                return first[: -len(ext)]
        return first

    @property
    def is_powershell(self) -> bool:
        return self.shell == "powershell"

    @property
    def is_cmd(self) -> bool:
        return self.shell == "cmd"

    def update(self, **kwargs) -> "Command":
        kwargs.setdefault("script", self.script)
        kwargs.setdefault("output", self.output)
        kwargs.setdefault("shell", self.shell)
        return Command(**kwargs)


@dataclass
class CorrectedCommand:
    script: str
    priority: int = DEFAULT_PRIORITY
    rule_name: str = ""

    def __hash__(self) -> int:
        return hash(self.script)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, CorrectedCommand) and other.script == self.script


@dataclass
class Rule:
    name: str
    match: Callable[[Command], bool]
    get_new_command: Callable[[Command], "str | List[str]"]
    priority: int = DEFAULT_PRIORITY
    requires_output: bool = True
    enabled_by_default: bool = True
    shells: Optional[frozenset] = None  # None == every shell
    module_path: str = ""

    @classmethod
    def from_path(cls, path: Path) -> Optional["Rule"]:
        name = path.stem
        spec = importlib.util.spec_from_file_location(f"oops_rule_{name}", path)
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return cls.from_module(module, name, str(path))

    @classmethod
    def from_module(cls, module, name: str, path: str = "") -> "Rule":
        shells = getattr(module, "shells", None)
        return cls(
            name=name,
            match=module.match,
            get_new_command=module.get_new_command,
            priority=getattr(module, "priority", DEFAULT_PRIORITY),
            requires_output=getattr(module, "requires_output", True),
            enabled_by_default=getattr(module, "enabled_by_default", True),
            shells=frozenset(shells) if shells else None,
            module_path=path,
        )

    def supports(self, shell: str) -> bool:
        return self.shells is None or shell in self.shells

    def is_match(self, command: Command) -> bool:
        if not self.supports(command.shell):
            return False
        if self.requires_output and not command.output:
            return False
        try:
            return bool(self.match(command))
        except Exception as exc:  # a broken rule must never break the tool
            _debug(f"rule {self.name} crashed in match: {exc!r}")
            return False

    def get_corrected_commands(self, command: Command) -> Iterable[CorrectedCommand]:
        try:
            new = self.get_new_command(command)
        except Exception as exc:
            _debug(f"rule {self.name} crashed in get_new_command: {exc!r}")
            return []
        if isinstance(new, str):
            new = [new]
        out = []
        for n, script in enumerate(new or []):
            if script and script.strip() and script.strip() != command.script:
                # Later suggestions from one rule rank slightly below earlier ones.
                out.append(CorrectedCommand(script.strip(), (n + 1) * self.priority, self.name))
        return out


def _debug(msg: str) -> None:
    from .conf import settings

    if settings.debug:
        print(f"[oops debug] {msg}", file=sys.stderr)
