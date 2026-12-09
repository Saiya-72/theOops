"""Utilities for writing rules (also intended for user rules)."""
from __future__ import annotations

import functools
import re
from typing import List, Optional, Tuple

from .shells import get_shell
from .types import Command

_NOT_FOUND = [
    # PowerShell 5.1 / 7+
    r"The term '(?P<name>.+?)' is not recognized as (?:the|a) name of a cmdlet",
    # cmd.exe
    r"^'(?P<name>.+?)' is not recognized as an internal or external command",
]

_UNIX_FLAG = re.compile(r"^--?[A-Za-z0-9]")


@functools.lru_cache(maxsize=None)
def shell_for(name: str):
    return get_shell(name)


def not_found_name(command: Command) -> Optional[str]:
    """Name of the program the shell couldn't find, if that's what happened."""
    for pattern in _NOT_FOUND:
        m = re.search(pattern, command.output, re.M | re.I)
        if m:
            return m.group("name")
    return None


def is_param_not_found(command: Command) -> Optional[str]:
    """PowerShell: 'A parameter cannot be found that matches parameter name X'."""
    m = re.search(r"A parameter cannot be found that matches parameter name '([^']+)'",
                  command.output)
    return m.group(1) if m else None


SEPARATORS_PS = re.compile(r"(\s*(?:\|\||&&|\||;)\s*)")
SEPARATORS_CMD = re.compile(r"(\s*(?:\|\||&&|\||&)\s*)")


def split_segments(command: Command) -> List[str]:
    """Split a script into pipeline/sequence segments, keeping separators.

    Quotes are respected; result alternates segment, separator, segment...
    """
    sep_re = SEPARATORS_PS if command.is_powershell else SEPARATORS_CMD
    out, buf, quote = [], "", None
    i, s = 0, command.script
    while i < len(s):
        ch = s[i]
        if quote:
            buf += ch
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in "\"'":
            quote = ch
            buf += ch
            i += 1
            continue
        m = sep_re.match(s, i)
        if m and m.group(1).strip():
            out.extend([buf, m.group(1)])
            buf = ""
            i = m.end()
            continue
        buf += ch
        i += 1
    out.append(buf)
    return out


def first_word(segment: str) -> str:
    parts = segment.strip().split(None, 1)
    return parts[0] if parts else ""


def parse_unix_args(args: List[str]) -> Tuple[set, List[str]]:
    """Split ['-rf', '--force', 'x'] into ({'r','f','force'}, ['x'])."""
    flags, positional = set(), []
    for a in args:
        if a == "--":
            continue
        if a.startswith("--") and len(a) > 2:
            flags.add(a[2:].split("=", 1)[0].lower())
        elif _UNIX_FLAG.match(a):
            body = a[1:]
            if body.isdigit():
                flags.add(body)
            else:
                flags.update(body)
        else:
            positional.append(a)
    return flags, positional


def to_backslashes(arg: str) -> str:
    if "://" in arg or arg.startswith("/") and len(arg) <= 3:
        return arg  # URLs and switches like /s
    return arg.replace("/", "\\")
