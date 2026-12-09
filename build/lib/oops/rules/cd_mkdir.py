"""cd into a folder that doesn't exist yet  ->  create it, then cd"""
from oops.helpers import shell_for

priority = 1300
CD = {"cd", "chdir", "set-location", "sl"}
ERRORS = ("cannot find path", "because it does not exist", "system cannot find the path",
          "itemnotfoundexception")


def match(command):
    return (command.name in CD and len(command.script_parts) >= 2
            and any(e in command.output.lower() for e in ERRORS))


def get_new_command(command):
    target = [a for a in command.script_parts[1:] if a.lower() != "/d"][-1]
    shell = shell_for(command.shell)
    mk = (f"New-Item -ItemType Directory -Force -Path {target} | Out-Null"
          if command.is_powershell else f"mkdir {target}")
    return shell.and_(mk, command.script)
