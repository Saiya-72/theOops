"""Needs elevation:  net stop spooler  ->  gsudo net stop spooler  (or Start-Process -Verb RunAs)"""
from oops.helpers import shell_for

priority = 1100

SIGNS = ("access is denied", "requires elevation", "run as administrator",
         "administrator privileges", "elevated privileges", "requested operation requires",
         "you do not have sufficient privileges", "unauthorizedaccessexception",
         "access to the path", "permissiondenied")


def match(command):
    out = command.output.lower()
    if "running scripts is disabled" in out or "execution_policies" in out:
        return False
    if command.name in ("sudo", "gsudo") or "runas" in command.script.lower():
        return False
    return any(s in out for s in SIGNS)


def get_new_command(command):
    return shell_for(command.shell).elevate(command.script)
