"""Unix-style paths in cmd:
    dir src/app     ->  dir src\\app
    ./build.bat     ->  .\\build.bat
    deploy.ps1      ->  powershell -NoProfile -ExecutionPolicy Bypass -File deploy.ps1"""
import re

from oops.helpers import not_found_name, to_backslashes
from oops.utils import replace_first_word, rest_of

shells = ["cmd"]
priority = 600

ERRORS = ("Invalid switch", "Parameter format not correct", "syntax of the command is incorrect",
          "Invalid parameter", "cannot find the path specified", "cannot find the file specified")


def match(command):
    first = command.script_parts[0] if command.script_parts else ""
    if first.startswith("./") or first.startswith(".\\") and first.lower().endswith(".ps1"):
        return True
    if not any(e.lower() in command.output.lower() for e in ERRORS):
        return False
    return any(re.search(r"\w/\w", p) and "://" not in p for p in command.script_parts)


def get_new_command(command):
    first = command.script_parts[0]
    if first.lower().endswith(".ps1"):
        return (f"powershell -NoProfile -ExecutionPolicy Bypass -File "
                f"{to_backslashes(first)} {rest_of(command.script)}").strip()
    parts = [to_backslashes(p) if (re.search(r"\w/\w", p) or p.startswith("./")) else p
             for p in command.script_parts]
    return " ".join(parts)
