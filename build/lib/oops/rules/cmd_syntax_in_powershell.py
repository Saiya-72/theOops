"""cmd-only switches typed into PowerShell:  dir /s *.log  ->  cmd /c dir /s *.log"""
import re

shells = ["powershell"]
priority = 800

CMD_ONLY = {"dir", "del", "erase", "copy", "move", "rd", "rmdir", "md", "type", "ren",
            "rename", "mklink", "assoc", "ftype", "ver", "vol"}


def match(command):
    return (command.name in CMD_ONLY
            and any(re.fullmatch(r"/[A-Za-z?](:\S*)?", p) for p in command.script_parts[1:])
            or command.name in ("mklink", "assoc", "ftype", "ver", "vol")
            and "is not recognized" in command.output)


def get_new_command(command):
    return f"cmd /c {command.script}"
