"""winget isntall git -> winget install git;  winget install foo (not found) -> winget search foo"""
import re

from oops.utils import get_close_matches, replace_argument

priority = 1000
COMMANDS = ["install", "show", "source", "search", "list", "upgrade", "uninstall", "hash",
            "validate", "settings", "features", "export", "import", "pin", "configure",
            "download", "repair"]


def match(command):
    if command.name != "winget":
        return False
    return ("Unrecognized command" in command.output
            or "No package found matching input criteria" in command.output)


def get_new_command(command):
    m = re.search(r"Unrecognized command:?\s*'([^']+)'", command.output)
    if m:
        return [replace_argument(command.script, m.group(1), c)
                for c in get_close_matches(m.group(1), COMMANDS)]
    parts = command.script_parts
    if len(parts) >= 3 and parts[1] in ("install", "upgrade", "show", "uninstall"):
        query = next((p for p in parts[2:] if not p.startswith("-")), None)
        if query:
            return f"winget search {query}"
    return []
