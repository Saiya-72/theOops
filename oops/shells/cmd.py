"""cmd.exe support: doskey macro + console history + a temp batch file for the fix."""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional

from ..conf import config_dir
from ..utils import WINDOWS
from .base import Shell

CMD_BUILTINS = [
    "assoc", "break", "call", "cd", "chdir", "cls", "color", "copy", "date", "del",
    "dir", "echo", "endlocal", "erase", "exit", "for", "ftype", "goto", "if", "md",
    "mkdir", "mklink", "move", "path", "pause", "popd", "prompt", "pushd", "rd", "rem",
    "ren", "rename", "rmdir", "set", "setlocal", "shift", "start", "time", "title",
    "type", "ver", "verify", "vol",
]


class Cmd(Shell):
    name = "cmd"
    friendly_name = "Command Prompt (cmd.exe)"
    builtins = CMD_BUILTINS

    def rerun_argv(self, script: str):
        comspec = os.environ.get("COMSPEC", "cmd.exe")
        # A plain string: Windows passes it verbatim, which is what cmd /s /c expects.
        return f'"{comspec}" /d /s /c "{script}"'

    def and_(self, *commands: str) -> str:
        return " && ".join(commands)

    def _elevate_fallback(self, script: str) -> str:
        cwd = os.getcwd().replace("'", "''")
        body = f"cd /d \"{cwd}\" && {script}".replace("'", "''")
        ps = f"Start-Process cmd.exe -Verb RunAs -ArgumentList '/k {body}'"
        return f"powershell -NoProfile -EncodedCommand {self.encode_ps(ps)} & rem as admin: {script}"

    # ---- history ---------------------------------------------------------
    def last_command(self, alias_name: str) -> Optional[str]:
        for line in reversed(self._history()):
            line = line.strip()
            if line and not re.match(rf"^{re.escape(alias_name)}(\s|$)", line, re.I):
                return line
        return None

    def _history(self) -> List[str]:
        if not WINDOWS:
            return []
        try:
            return self._history_ctypes()
        except Exception:
            pass
        try:
            res = subprocess.run(["doskey", "/history"], stdin=subprocess.DEVNULL,
                                 capture_output=True, shell=True)
            return self.decode(res.stdout).splitlines()
        except OSError:
            return []

    @staticmethod
    def _history_ctypes() -> List[str]:
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.windll.kernel32
        k32.GetConsoleCommandHistoryLengthW.argtypes = [wintypes.LPWSTR]
        k32.GetConsoleCommandHistoryW.argtypes = [wintypes.LPWSTR, wintypes.DWORD, wintypes.LPWSTR]
        exe = ctypes.create_unicode_buffer("cmd.exe")
        size = k32.GetConsoleCommandHistoryLengthW(exe)  # in bytes
        if not size:
            raise OSError("no console history")
        buf = ctypes.create_unicode_buffer(size // 2 + 1)
        got = k32.GetConsoleCommandHistoryW(buf, size, exe)
        if not got:
            raise OSError("GetConsoleCommandHistoryW failed")
        return [c for c in buf[: got // 2].split("\0") if c]

    # ---- handing the fix back -------------------------------------------
    @staticmethod
    def to_batch(script: str) -> str:
        """Make an interactively-typed line safe to run from a .cmd file."""
        if re.search(r"(?i)\bfor\b", script):
            # for-loop variables are %i at the prompt but %%i inside batch files
            script = re.sub(r"(?<!%)%(?=~?[a-zA-Z]+(?:[^\w%]|$))", "%%", script)
        return "@" + script + "\r\n"

    def write_fix(self, script: str, out_file: str) -> None:
        enc = self.console_encoding() if WINDOWS else "utf-8"
        Path(out_file).write_bytes(self.to_batch(script).encode(enc, errors="replace"))

    # ---- integration -----------------------------------------------------
    @staticmethod
    def fix_file() -> str:
        return str(Path(tempfile.gettempdir()) / "oops-fix.cmd")

    def app_alias(self, alias_name: str, python_exe: str) -> str:
        # doskey syntax: $* = macro arguments, $T = command separator, $G = '>'
        fix = self.fix_file()
        return (f'{alias_name}="{python_exe}" -m oops --shell cmd --alias-name {alias_name} '
                f'--out-file "{fix}" $* $T if exist "{fix}" call "{fix}" $T del "{fix}" 2$Gnul')

    def install(self, alias_name: str, python_exe: str) -> str:
        if not WINDOWS:
            raise RuntimeError("cmd integration can only be installed on Windows.")
        import winreg

        macro_file = config_dir() / "macros.doskey"
        macro_file.parent.mkdir(parents=True, exist_ok=True)
        macro_file.write_text(self.app_alias(alias_name, python_exe) + "\n",
                              encoding=self.console_encoding())
        load = f'doskey /macrofile="{macro_file}"'
        key_path = r"Software\Microsoft\Command Processor"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            try:
                current, _ = winreg.QueryValueEx(key, "AutoRun")
            except FileNotFoundError:
                current = ""
            if "macros.doskey" in current and "oops" in current:
                return f"Already installed (AutoRun loads {macro_file})"
            new = f"{current} & {load}" if current.strip() else load
            winreg.SetValueEx(key, "AutoRun", 0, winreg.REG_EXPAND_SZ, new)
        return (f"Wrote {macro_file} and added it to HKCU\\{key_path}\\AutoRun.\n"
                f"Open a new cmd window, or run now: {load}")
