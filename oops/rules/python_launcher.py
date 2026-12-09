"""Windows Python naming:  python3 app.py -> py -3 app.py,  pip install x -> py -m pip install x"""
import re

from oops.helpers import not_found_name
from oops.utils import rest_of

priority = 700
STORE_STUB = "Python was not found; run without arguments to install from the Microsoft Store"


def _name(command):
    missing = (not_found_name(command) or "").lower()
    if missing in ("python", "python3", "pip", "pip3", "python2", "pip2"):
        return missing
    if STORE_STUB in command.output and command.name in ("python", "python3"):
        return command.name
    return None


def match(command):
    return _name(command) is not None


def get_new_command(command):
    name = _name(command)
    rest = rest_of(command.script)
    tail = (" " + rest) if rest else ""
    if name.startswith("pip"):
        ver = " -3" if name == "pip3" else (" -2" if name == "pip2" else "")
        return [f"py{ver} -m pip{tail}", f"python -m pip{tail}"]
    if name == "python3":
        return [f"py -3{tail}", f"python{tail}"]
    if name == "python2":
        return [f"py -2{tail}"]
    return [f"py{tail}"]
