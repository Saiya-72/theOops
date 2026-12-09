"""git pull with no tracking branch  ->  set upstream, then pull"""
import re

from oops.helpers import shell_for

priority = 1000


def match(command):
    return (command.name == "git" and "pull" in command.script_parts
            and "There is no tracking information for the current branch" in command.output)


def get_new_command(command):
    m = re.search(r"git branch --set-upstream-to=\S+/<branch>\s+(\S+)", command.output)
    branch = m.group(1) if m else None
    if not branch:
        return []
    shell = shell_for(command.shell)
    return [f"git pull origin {branch}",
            shell.and_(f"git branch --set-upstream-to=origin/{branch} {branch}", command.script)]
