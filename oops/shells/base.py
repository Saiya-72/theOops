"""Shared shell behaviour: rerunning commands with a timeout, elevation helpers."""
from __future__ import annotations

import base64
import os
import subprocess
import sys
import threading
from typing import List, Optional, Sequence, Set

from ..utils import WINDOWS, get_all_executables, which


class Shell:
    name = "generic"
    friendly_name = "Shell"
    builtins: Sequence[str] = ()

    # ---- running ---------------------------------------------------------
    def rerun_argv(self, script: str) -> "List[str] | str":
        raise NotImplementedError

    def rerun(self, script: str, timeout: float) -> Optional[str]:
        """Run ``script`` again and return combined stdout+stderr, or None on failure."""
        env = dict(os.environ)
        env.update({"NO_COLOR": "1", "TERM": "dumb", "GIT_TERMINAL_PROMPT": "0",
                    "PYTHONIOENCODING": "utf-8"})
        for key in [k for k in env if k.startswith("OOPS_")]:
            env.pop(key)
        kwargs = {}
        if WINDOWS:
            kwargs["creationflags"] = 0x00000200  # CREATE_NEW_PROCESS_GROUP
        else:
            kwargs["start_new_session"] = True
        try:
            proc = subprocess.Popen(self.rerun_argv(script), stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    env=env, **kwargs)
        except OSError:
            return None
        chunks: List[bytes] = []

        def pump() -> None:  # incremental, so output printed before a timeout is kept
            for chunk in iter(lambda: proc.stdout.read1(65536), b""):
                chunks.append(chunk)

        reader = threading.Thread(target=pump, daemon=True)
        reader.start()
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self._kill_tree(proc)
        reader.join(1)
        return self.decode(b"".join(chunks))

    @staticmethod
    def _kill_tree(proc: subprocess.Popen) -> None:
        if WINDOWS:
            try:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
            except OSError:
                proc.kill()
        else:
            import signal
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                proc.kill()

    def decode(self, raw: bytes) -> str:
        for enc in ("utf-8", self.console_encoding()):
            try:
                return raw.decode(enc)
            except (UnicodeDecodeError, LookupError):
                continue
        return raw.decode("utf-8", errors="replace")

    @staticmethod
    def console_encoding() -> str:
        if WINDOWS:
            try:
                import ctypes
                cp = ctypes.windll.kernel32.GetConsoleOutputCP()
                if cp:
                    return "utf-8" if cp == 65001 else f"cp{cp}"
            except Exception:
                pass
            return "mbcs"
        return sys.getdefaultencoding()

    # ---- knowledge -------------------------------------------------------
    def known_commands(self) -> List[str]:
        return sorted(set(self.builtins) | set(get_all_executables()))

    def demoted_commands(self) -> Set[str]:
        """Known commands that should lose ties to equally close ones."""
        return set()

    # ---- composition -----------------------------------------------------
    def and_(self, *commands: str) -> str:
        raise NotImplementedError

    def elevate(self, script: str) -> str:
        """Wrap ``script`` so it runs as administrator."""
        for tool in ("gsudo", "sudo"):
            if which(tool):
                return f"{tool} {script}"
        return self._elevate_fallback(script)

    def _elevate_fallback(self, script: str) -> str:
        raise NotImplementedError

    @staticmethod
    def encode_ps(script: str) -> str:
        return base64.b64encode(script.encode("utf-16-le")).decode("ascii")

    # ---- integration -----------------------------------------------------
    def app_alias(self, alias_name: str, python_exe: str) -> str:
        raise NotImplementedError

    def install(self, alias_name: str, python_exe: str) -> str:
        raise NotImplementedError
