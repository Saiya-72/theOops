"""cd into a mistyped folder:  cd Documnets\\projcts  ->  cd Documents\\projects"""
import os
import re

from oops.utils import get_close_matches

priority = 900
CD = {"cd", "chdir", "set-location", "sl", "pushd"}
ERRORS = ("cannot find path", "because it does not exist", "system cannot find the path",
          "system cannot find the file", "itemnotfoundexception", "pathnotfound")


def _target(command):
    args = [a for a in command.script_parts[1:]
            if a.lower() not in ("/d", "-path", "-literalpath")]
    return args[-1].strip("\"'") if args else None


def match(command):
    return (command.name in CD and _target(command) is not None
            and any(e in command.output.lower() for e in ERRORS))


def _fix_path(path):
    path = path.replace("/", "\\")
    drive, rest = os.path.splitdrive(path)
    parts = [p for p in rest.split("\\") if p]
    cur = drive + ("\\" if rest.startswith("\\") else "") if drive or rest.startswith("\\") else "."
    fixed = []
    for part in parts:
        candidate = os.path.join(cur, part)
        if part in (".", "..") or os.path.isdir(candidate):
            fixed.append(part)
            cur = candidate
            continue
        try:
            dirs = [d.name for d in os.scandir(cur) if d.is_dir()]
        except OSError:
            return None
        best = get_close_matches(part, dirs, n=1, cutoff=0.5)
        if not best:
            return None
        fixed.append(best[0])
        cur = os.path.join(cur, best[0])
    prefix = drive + ("\\" if rest.startswith("\\") else "")
    return prefix + "\\".join(fixed)


def get_new_command(command):
    target = _target(command)
    fixed = _fix_path(target)
    if not fixed or fixed == target.replace("/", "\\"):
        return []
    quoted = f'"{fixed}"' if " " in fixed else fixed
    return re.sub(re.escape(command.script_parts[-1]) + r"\s*$", lambda _: quoted,
                  command.script, count=1)
