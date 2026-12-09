"""git brnch  ->  git branch   (uses git's own suggestions)"""
import re

from oops.utils import replace_argument

priority = 1000


def match(command):
    return (command.name == "git" and "is not a git command" in command.output
            and ("most similar command" in command.output or "Did you mean" in command.output))


def get_new_command(command):
    broken = re.search(r"git: '([^']*)' is not a git command", command.output).group(1)
    lines = command.output.splitlines()
    idx = next(i for i, l in enumerate(lines)
               if "most similar command" in l or "Did you mean" in l)
    suggestions = []
    for line in lines[idx + 1:]:
        if not line.strip():
            if suggestions:
                break
            continue
        if not line[:1].isspace():
            break
        suggestions.append(line.strip())
    return [replace_argument(command.script, broken, s) for s in suggestions]
