"""git push on a new branch  ->  git push --set-upstream origin <branch>"""
import re

priority = 1000


def match(command):
    return (command.name == "git" and "push" in command.script_parts
            and "git push --set-upstream" in command.output)


def get_new_command(command):
    m = re.search(r"(git push --set-upstream \S+ \S+)", command.output)
    suggested = m.group(1)
    # keep extra flags the user passed (e.g. --force-with-lease)
    extra = [p for p in command.script_parts[2:] if p.startswith("-")
             and p not in ("-u", "--set-upstream")]
    return " ".join([suggested] + extra)
