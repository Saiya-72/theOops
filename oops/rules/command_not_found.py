"""Typo in a program / cmdlet name:  gti status  ->  git status"""
from oops.helpers import not_found_name, shell_for
from oops.utils import get_close_matches, replace_argument

priority = 1500


def match(command):
    name = not_found_name(command)
    return bool(name) and "\\" not in name and "/" not in name


def get_new_command(command):
    missing = not_found_name(command)
    shell = shell_for(command.shell)
    candidates = [c for c in get_close_matches(missing, shell.known_commands(),
                                               demote=shell.demoted_commands())
                  if c.lower() != missing.lower()]
    return [replace_argument(command.script, missing, c) for c in candidates]
