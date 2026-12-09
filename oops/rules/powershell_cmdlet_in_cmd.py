"""A PowerShell cmdlet typed into cmd:  Get-Process  ->  powershell -NoProfile -Command "Get-Process" """
import re

from oops.helpers import not_found_name

shells = ["cmd"]
priority = 400

VERBS = {"get", "set", "new", "remove", "add", "clear", "copy", "move", "rename", "start",
         "stop", "restart", "test", "invoke", "select", "where", "foreach", "sort", "out",
         "write", "read", "import", "export", "convertto", "convertfrom", "format", "measure",
         "resolve", "join", "split", "enable", "disable", "install", "uninstall", "update",
         "expand", "compress", "push", "pop", "wait", "show", "find", "register", "unregister"}


def match(command):
    name = not_found_name(command) or ""
    m = re.fullmatch(r"([A-Za-z]+)-[A-Za-z]+", name)
    return bool(m) and m.group(1).lower() in VERBS


def get_new_command(command):
    body = command.script.replace('"', '\\"')
    return f'powershell -NoProfile -Command "{body}"'
