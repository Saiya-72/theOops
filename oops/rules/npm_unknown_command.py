"""npm isntall  ->  npm install"""
import re

from oops.utils import replace_argument

priority = 1000


def match(command):
    return command.name in ("npm", "npm.cmd") and "Unknown command:" in command.output \
        and "Did you mean" in command.output


def get_new_command(command):
    broken = re.search(r'Unknown command: "([^"]+)"', command.output).group(1)
    sugg = re.findall(r"^\s+npm (\S+)", command.output, re.M)
    return [replace_argument(command.script, broken, s) for s in dict.fromkeys(sugg)]
