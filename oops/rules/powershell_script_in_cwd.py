"""PowerShell won't run scripts from the current folder without a path:
    build.ps1  ->  .\\build.ps1"""
import os

from oops.helpers import not_found_name
from oops.utils import replace_first_word

shells = ["powershell"]
priority = 200


def match(command):
    name = not_found_name(command)
    if not name or "\\" in name or "/" in name:
        return False
    return any(os.path.isfile(name + ext) for ext in ("", ".ps1", ".cmd", ".bat", ".exe"))


def get_new_command(command):
    return replace_first_word(command.script, ".\\" + command.script_parts[0])
