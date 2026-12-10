"""Entry point: `python -m oops ...`"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .conf import settings
from .corrector import get_corrected_commands, get_rules, needs_output
from .shells import get_shell
from .shells.cmd import Cmd
from .types import Command
from .ui import select_command, show


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="oops", description="Fix your last Windows shell command.")
    p.add_argument("--version", action="version", version=f"oops {__version__}")
    p.add_argument("--alias", metavar="SHELL", help="print the integration for powershell|cmd")
    p.add_argument("--install", metavar="SHELL", help="install the integration for powershell|cmd")
    p.add_argument("--profile", help="PowerShell profile file to install into (default: auto)")
    p.add_argument("--alias-name", default="oops", help="name of the shell command (default: oops)")
    p.add_argument("--shell", help="shell the command came from: powershell|cmd")
    p.add_argument("--command", help="command to fix (default: last one in shell history)")
    p.add_argument("--output", help="output of the failed command (skips re-running it)")
    p.add_argument("--out-file", help="write the chosen fix here instead of stdout")
    p.add_argument("-y", "--yes", action="store_true", help="use the first fix without asking")
    p.add_argument("--no-rerun", action="store_true", help="never re-run the command")
    p.add_argument("--list-rules", action="store_true", help="list enabled rules and exit")
    p.add_argument("--init-config", action="store_true", help="create settings.json and rules/ dir")
    p.add_argument("--debug", action="store_true")
    return p


def _python_exe() -> str:
    exe = sys.executable
    # Prefer python.exe over pythonw.exe so the console UI works.
    if exe.lower().endswith("pythonw.exe"):
        exe = exe[:-len("pythonw.exe")] + "python.exe"
    return exe


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.debug:
        settings.debug = True

    if args.alias:
        shell = get_shell(args.alias)
        print(shell.app_alias(args.alias_name, _python_exe()))
        return 0
    if args.install:
        try:
            shell = get_shell(args.install)
            if args.profile and shell.name == "powershell":
                print(shell.install(args.alias_name, _python_exe(), profile=args.profile))
            else:
                print(shell.install(args.alias_name, _python_exe()))
        except Exception as exc:
            print(f"oops: install failed: {exc}", file=sys.stderr)
            return 1
        return 0
    if args.init_config:
        print(f"Settings: {settings.write_default()}")
        return 0
    if args.list_rules:
        for rule in get_rules():
            shells = ",".join(sorted(rule.shells)) if rule.shells else "all"
            print(f"{rule.priority:>5}  {rule.name:<32} [{shells}]")
        return 0

    return fix(args)


def fix(args: argparse.Namespace) -> int:
    shell = get_shell(args.shell)
    if os.environ.get("OOPS_CWD"):
        try:
            os.chdir(os.environ["OOPS_CWD"])
        except OSError:
            pass
    if args.out_file:
        try:
            Path(args.out_file).unlink()  # never re-run a stale fix
        except OSError:
            pass

    script = args.command or os.environ.get("OOPS_COMMAND")
    if not script and isinstance(shell, Cmd):
        script = shell.last_command(args.alias_name)
    if not script or not script.strip():
        show("oops: no previous command to fix.\n")
        return 1

    output = args.output if args.output is not None else os.environ.get("OOPS_OUTPUT", "")
    rules = get_rules()
    if not output and settings.rerun and not args.no_rerun and needs_output(rules, shell.name):
        output = _rerun(shell, script)

    command = Command(script, output or "", shell.name)
    if settings.debug:
        show(f"[oops debug] {command!r}\n")
    chosen = select_command(get_corrected_commands(command, rules),
                            confirm=settings.require_confirmation and not args.yes)
    if chosen is None:
        return 1

    if args.out_file:
        if isinstance(shell, Cmd):
            shell.write_fix(chosen.script, args.out_file)
        else:
            Path(args.out_file).write_text(chosen.script, encoding="utf-8")
    else:
        print(chosen.script)
    return 0


def _rerun(shell, script: str) -> str:
    name = Command(script, "", shell.name).name
    if name in {b.lower() for b in settings.rerun_blocklist}:
        if settings.debug:
            show(f"[oops debug] not re-running blocklisted command {name!r}\n")
        return ""
    slow = name in {s.lower() for s in settings.slow_commands}
    timeout = settings.wait_slow_command if slow else settings.wait_command
    output = shell.rerun(script, timeout)
    if output is None:
        argv = shell.rerun_argv(script)
        exe = argv[0] if isinstance(argv, list) else argv.split()[0]
        show(f"oops: couldn't re-run the command to read its error ({exe!r} failed to start).\n")
    return output or ""


if __name__ == "__main__":
    sys.exit(main())
