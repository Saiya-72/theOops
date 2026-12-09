"""Interactive picker drawn on stderr so stdout/out-file stay clean."""
from __future__ import annotations

import os
import sys
from typing import List, Optional

from .types import CorrectedCommand
from .utils import WINDOWS

UP, DOWN, ENTER, ABORT = "up", "down", "enter", "abort"


def _enable_vt() -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if not WINDOWS:
        return sys.stderr.isatty()
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        handle = k32.GetStdHandle(-12)  # STD_ERROR_HANDLE
        mode = ctypes.c_uint32()
        if not k32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(k32.SetConsoleMode(handle, mode.value | 0x0004))  # VT processing
    except Exception:
        return False


COLOR = _enable_vt()


def _c(code: str, text: str) -> str:
    return f"\x1b[{code}m{text}\x1b[0m" if COLOR else text


def read_key() -> str:
    if WINDOWS:
        import msvcrt  # reads the console directly, even when stdin is piped
        ch = msvcrt.getwch()
        if ch in ("\x00", "\xe0"):
            ch2 = msvcrt.getwch()
            return {"H": UP, "P": DOWN}.get(ch2, "")
    else:
        import termios
        import tty
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            ch = sys.stdin.read(1)
            if ch == "\x1b":
                seq = sys.stdin.read(2)
                return {"[A": UP, "[B": DOWN}.get(seq, ABORT)
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
    if ch in ("\r", "\n"):
        return ENTER
    if ch in ("\x03", "\x1b", "q"):
        return ABORT
    if ch in ("k", "w"):
        return UP
    if ch in ("j", "s"):
        return DOWN
    return ""


def show(text: str) -> None:
    sys.stderr.write(text)
    sys.stderr.flush()


def _line(cmd: CorrectedCommand, idx: int, total: int) -> str:
    nav = _c("2", f"[{idx + 1}/{total}] ") if total > 1 else ""
    keys = "enter / ↑ / ↓ / ctrl+c" if total > 1 else "enter / ctrl+c"
    return f"{nav}{_c('1;32', cmd.script)} {_c('2', '[' + keys + ']')}"


def select_command(commands: List[CorrectedCommand], confirm: bool) -> Optional[CorrectedCommand]:
    if not commands:
        show(_c("33", "oops: no fix found for that one.\n"))
        return None
    if not confirm:
        show(_c("1;32", commands[0].script) + "\n")
        return commands[0]
    if not WINDOWS and not sys.stdin.isatty():
        show("oops: not an interactive terminal; rerun with --yes\n")
        return None
    idx = 0
    show(_line(commands[idx], idx, len(commands)))
    while True:
        key = read_key()
        if key == ENTER:
            show("\r\x1b[K" if COLOR else "\n")
            show(_c("1;32", commands[idx].script) + "\n")
            return commands[idx]
        if key == ABORT:
            show("\n" + _c("31", "aborted") + "\n")
            return None
        if key in (UP, DOWN):
            idx = (idx + (-1 if key == UP else 1)) % len(commands)
            if COLOR:
                show("\r\x1b[K" + _line(commands[idx], idx, len(commands)))
            else:
                show("\n" + _line(commands[idx], idx, len(commands)))
