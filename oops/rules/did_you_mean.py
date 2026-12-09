"""Any CLI that prints "Did you mean `x`?" (cargo, rustup, dotnet tools, gh, ...)"""
import difflib
import re

from oops.utils import replace_argument

priority = 1200
HANDLED = {"git", "npm", "npm.cmd"}
PATTERN = re.compile(r"did you mean(?: this| one of these| the command)?[?:]?\s*[`'\"]?"
                     r"(?:\w+ )?([\w:.\-]+)[`'\"]?", re.I)


def _pair(command):
    m = PATTERN.search(command.output)
    if not m:
        return None
    suggestion = m.group(1)
    best = max(command.script_parts[1:] or [""],
               key=lambda w: difflib.SequenceMatcher(None, w.lower(), suggestion.lower()).ratio())
    ratio = difflib.SequenceMatcher(None, best.lower(), suggestion.lower()).ratio()
    if not best or best == suggestion or ratio < 0.5:
        return None
    return best, suggestion


def match(command):
    return command.name not in HANDLED and _pair(command) is not None


def get_new_command(command):
    old, new = _pair(command)
    return replace_argument(command.script, old, new)
