"""Windows PowerShell 5.1 has no && / || :
    git add . && git commit  ->  git add .; if ($?) { git commit }"""
from oops.helpers import split_segments

shells = ["powershell"]
priority = 100


def match(command):
    return ("is not a valid statement separator in this version" in command.output
            and ("&&" in command.script or "||" in command.script))


def get_new_command(command):
    parts = split_segments(command)
    out = parts[0].strip()
    for i in range(1, len(parts), 2):
        sep, nxt = parts[i].strip(), parts[i + 1].strip()
        if sep == "&&":
            out = f"{out}; if ($?) {{ {nxt} }}"
        elif sep == "||":
            out = f"{out}; if (-not $?) {{ {nxt} }}"
        else:
            out = f"{out} {sep} {nxt}" if sep == "|" else f"{out}{sep} {nxt}"
    return out
