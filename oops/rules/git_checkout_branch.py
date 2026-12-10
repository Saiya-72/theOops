"""git checkout feture  ->  git checkout feature   /   git checkout -b feture"""
import re
import subprocess

from oops.utils import get_close_matches, replace_argument

priority = 1000


def _branches():
    try:
        res = subprocess.run(["git", "branch", "-a", "--format=%(refname:short)"],
                             stdin=subprocess.DEVNULL, capture_output=True, text=True,
                             timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return []
    names = set()
    for b in res.stdout.splitlines():
        b = b.strip()
        if not b or b.endswith("/HEAD"):
            continue
        names.add(b.split("/", 1)[1] if b.startswith("origin/") else b)
    return sorted(names)


def _missing(command):
    m = re.search(r"pathspec '([^']+)' did not match any file\(s\) known to git", command.output) \
        or re.search(r"fatal: invalid reference: (\S+)", command.output)
    return m.group(1) if m else None


def match(command):
    return (command.name == "git" and len(command.script_parts) >= 3
            and command.script_parts[1] in ("checkout", "switch") and _missing(command) is not None)


def get_new_command(command):
    missing = _missing(command)
    fixes = [replace_argument(command.script, missing, b)
             for b in get_close_matches(missing, _branches()) if b != missing]
    sub = command.script_parts[1]
    create = "-b" if sub == "checkout" else "-c"
    fixes.append(command.script.replace(f"{sub} ", f"{sub} {create} ", 1))
    return fixes
