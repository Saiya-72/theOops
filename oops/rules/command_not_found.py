"""Typo in a program / cmdlet name:  gti status  ->  git status"""
from oops.helpers import not_found_name, shell_for
from oops.utils import get_close_matches, replace_argument

priority = 1500


def match(command):
    name = not_found_name(command)
    return bool(name) and "\\" not in name and "/" not in name


def get_new_command(command):
    missing = not_found_name(command)
    known = shell_for(command.shell).known_commands()
    candidates = [c for c in get_close_matches(missing, known) if c.lower() != missing.lower()]
    return [replace_argument(command.script, missing, c) for c in candidates]
