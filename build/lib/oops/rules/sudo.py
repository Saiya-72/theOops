"""`sudo` habit on a machine without sudo:  sudo choco install git  ->  (elevated) choco install git"""
from oops.helpers import not_found_name, shell_for
from oops.utils import rest_of

priority = 150


def match(command):
    return command.name == "sudo" and (not_found_name(command) or "").lower() == "sudo" \
        and bool(rest_of(command.script))


def get_new_command(command):
    rest = rest_of(command.script)
    shell = shell_for(command.shell)
    return [shell.elevate(rest), rest]
