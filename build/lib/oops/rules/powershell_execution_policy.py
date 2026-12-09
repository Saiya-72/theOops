"""Script blocked by execution policy.

    npm install        ->  npm.cmd install      (npm/npx/yarn/pnpm .ps1 shims)
    .\\setup.ps1 -Dev   ->  powershell -ExecutionPolicy Bypass -File .\\setup.ps1 -Dev
"""
import os
import re

from oops.helpers import shell_for
from oops.utils import replace_first_word, rest_of

shells = ["powershell"]
priority = 300

SHIMS = {"npm", "npx", "yarn", "pnpm", "pnpx", "tsc", "ng", "vue", "nest", "vite", "eslint",
         "prettier", "firebase", "netlify", "vercel", "nodemon", "corepack"}


def match(command):
    out = command.output
    return ("running scripts is disabled on this system" in out
            or ("UnauthorizedAccess" in out and "about_Execution_Policies" in out)
            or "is not digitally signed" in out)


def get_new_command(command):
    fixes = []
    m = re.search(r"File (.+?\.ps1) cannot be loaded", command.output)
    blocked = m.group(1).strip() if m else ""
    name = command.name
    if blocked and os.path.isfile(blocked[:-4] + ".cmd") or name in SHIMS:
        fixes.append(replace_first_word(command.script, command.name + ".cmd"))
    exe = os.path.basename(shell_for("powershell").exe).replace(".exe", "") or "powershell"
    script = command.script_parts[0]
    if script.lower().endswith(".ps1"):
        args = rest_of(command.script)
        fixes.append(f"{exe} -NoProfile -ExecutionPolicy Bypass -File {script} {args}".strip())
    fixes.append(f"Set-ExecutionPolicy -Scope CurrentUser RemoteSigned -Force; {command.script}")
    return fixes
