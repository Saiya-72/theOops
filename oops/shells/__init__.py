from __future__ import annotations

import os

from .base import Shell
from .cmd import Cmd
from .powershell import PowerShell

SHELLS = {"powershell": PowerShell, "pwsh": PowerShell, "cmd": Cmd}


def get_shell(name: str | None = None) -> Shell:
    if name:
        try:
            return SHELLS[name.lower()]()
        except KeyError:
            raise ValueError(f"Unsupported shell {name!r}; use one of: powershell, cmd")
    # PowerShell sets PSModulePath with a user Documents path; cmd launched from it inherits
    # it too, so prefer the explicit --shell the integrations always pass.
    return PowerShell() if os.environ.get("PSModulePath") else Cmd()
