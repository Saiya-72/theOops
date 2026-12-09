"""Linux/macOS habits translated to the current Windows shell.

    ls -la          ->  Get-ChildItem -Force            |  dir /a
    rm -rf build    ->  Remove-Item -Recurse -Force build  |  rmdir /s /q build
    grep -ri todo . ->  Get-ChildItem . -Recurse -File | Select-String -Pattern todo
    touch a.txt     ->  New-Item -ItemType File -Path a.txt  |  type nul >> a.txt
    export FOO=bar  ->  $env:FOO = 'bar'                 |  set FOO=bar
"""
from oops.helpers import (first_word, is_param_not_found, not_found_name, parse_unix_args,
                          split_segments, to_backslashes)
from oops.utils import split_command

priority = 500


def _paths(pos, ps):
    return pos if ps else [to_backslashes(p) for p in pos]


def _join(*parts):
    return " ".join(p for p in parts if p)


def _ps_quote(s):
    if s[:1] in "\"'":
        return s
    return "'" + s.replace("'", "''") + "'"


def ls(flags, pos, ps):
    if ps:
        return _join("Get-ChildItem", *pos, "-Force" if "a" in flags or "all" in flags else "",
                     "-Recurse" if "R" in flags or "recursive" in flags else "")
    return _join("dir", *_paths(pos, ps), "/a" if "a" in flags else "",
                 "/s" if "R" in flags else "")


def cat(flags, pos, ps):
    return _join("Get-Content" if ps else "type", *_paths(pos, ps))


def grep(flags, pos, ps):
    if not pos:
        return None
    pattern, files = pos[0], pos[1:]
    recursive = bool({"r", "R", "recursive"} & flags)
    if ps:
        opts = _join("" if {"i", "ignore-case"} & flags else "-CaseSensitive",
                     "-NotMatch" if "v" in flags else "",
                     "-SimpleMatch" if "F" in flags else "")
        if recursive:
            return _join("Get-ChildItem", *(files or ["."]), "-Recurse -File |",
                         "Select-String -Pattern", _ps_quote(pattern), opts)
        return _join("Select-String -Pattern", _ps_quote(pattern),
                     ("-Path " + ",".join(files)) if files else "", opts)
    pat = pattern.strip("'\"")
    return _join("findstr", "/i" if "i" in flags else "", "/v" if "v" in flags else "",
                 "/n" if "n" in flags else "", "/s" if recursive else "",
                 f'/c:"{pat}"', *(_paths(files, ps) or (["*"] if recursive else [])))


def rm(flags, pos, ps):
    rec = bool({"r", "R", "recursive"} & flags)
    force = bool({"f", "force"} & flags)
    if ps:
        return _join("Remove-Item", ",".join(pos), "-Recurse" if rec else "",
                     "-Force" if force else "")
    if rec:
        return _join("rmdir /s", "/q" if force else "", *_paths(pos, ps))
    return _join("del", "/f /q" if force else "", *_paths(pos, ps))


def touch(flags, pos, ps):
    if not pos:
        return None
    if ps:
        return _join("New-Item -ItemType File -Path", ",".join(pos))
    return " & ".join(f"type nul >> {p}" for p in _paths(pos, ps))


def which(flags, pos, ps):
    return _join("Get-Command" if ps else "where", *pos)


def cp(flags, pos, ps):
    rec = bool({"r", "R", "recursive", "a"} & flags)
    if ps:
        return _join("Copy-Item", *pos, "-Recurse" if rec else "", "-Force" if "f" in flags else "")
    return _join("xcopy /e /i /y" if rec else "copy", *_paths(pos, ps))


def mv(flags, pos, ps):
    if ps:
        return _join("Move-Item", *pos, "-Force" if "f" in flags else "")
    return _join("move", "/y" if "f" in flags else "", *_paths(pos, ps))


def pwd(flags, pos, ps):
    return "Get-Location" if ps else "cd"


def clear(flags, pos, ps):
    return "Clear-Host" if ps else "cls"


def ifconfig(flags, pos, ps):
    return "ipconfig /all" if "a" in flags or pos else "ipconfig"


def ps_(flags, pos, ps):
    return "Get-Process" if ps else "tasklist"


def kill(flags, pos, ps):
    force = bool({"9", "KILL", "s"} & flags)
    pids = [p for p in pos if p.isdigit()]
    if not pids:
        return None
    if ps:
        return _join("Stop-Process -Id", ",".join(pids), "-Force" if force else "")
    return _join("taskkill", "/F" if force else "", *(f"/PID {p}" for p in pids))


def killall(flags, pos, ps):
    if not pos:
        return None
    if ps:
        return _join("Stop-Process -Name", ",".join(pos), "-Force" if "9" in flags else "")
    return _join("taskkill /F" if "9" in flags else "taskkill",
                 *(f"/IM {p if p.lower().endswith('.exe') else p + '.exe'}" for p in pos))


def export(flags, pos, ps):
    out = []
    for p in pos:
        if "=" not in p:
            continue
        k, v = p.split("=", 1)
        v = v.strip("'\"")
        out.append(f"$env:{k} = {_ps_quote(v)}" if ps else f"set {k}={v}")
    return ("; " if ps else " & ").join(out) or None


def mkdir(flags, pos, ps):
    if not pos:
        return None
    if ps:
        return _join("New-Item -ItemType Directory -Force -Path", ",".join(pos))
    return _join("mkdir", *_paths(pos, ps))  # cmd's mkdir already creates parents


def head(flags, pos, ps, tail=False):
    n = next((f for f in flags if f.isdigit()), "10")
    files = [p for p in pos if not p.isdigit()]
    nums = [p for p in pos if p.isdigit()]
    if "n" in flags and nums:
        n = nums[0]
    if not files:
        return None
    get = _join("Get-Content", files[0], f"-Tail {n}" if tail else f"-TotalCount {n}")
    if ps:
        return get
    return f'powershell -NoProfile -Command "{get}"'


def tail(flags, pos, ps):
    cmd = head(flags, pos, ps, tail=True)
    if cmd and ps and "f" in flags:
        cmd += " -Wait"
    return cmd


def man(flags, pos, ps):
    if not pos:
        return None
    return f"Get-Help {pos[0]} -Full" if ps else f"help {pos[0]}"


def ln(flags, pos, ps):
    if "s" not in flags or len(pos) != 2:
        return None
    target, link = pos
    if ps:
        return f"New-Item -ItemType SymbolicLink -Path {link} -Target {target}"
    return f"mklink {to_backslashes(link)} {to_backslashes(target)}"


TRANSLATORS = {
    "ls": ls, "cat": cat, "grep": grep, "egrep": grep, "rm": rm, "touch": touch,
    "which": which, "cp": cp, "mv": mv, "pwd": pwd, "clear": clear, "ifconfig": ifconfig,
    "ps": ps_, "kill": kill, "killall": killall, "pkill": killall, "export": export,
    "mkdir": mkdir, "head": head, "tail": tail, "man": man, "ln": ln,
}


def _target(command):
    """Which unix command in the script failed?"""
    missing = not_found_name(command)
    if missing and missing.lower() in TRANSLATORS:
        return missing.lower()
    if command.is_powershell and is_param_not_found(command):
        # e.g. `ls -la`: the alias exists but rejects unix-style flags
        for seg in split_segments(command)[::2]:
            word = first_word(seg).lower()
            if word in TRANSLATORS and any(a.startswith("-") for a in split_command(seg)[1:]):
                return word
    if command.is_cmd and command.name in ("mkdir", "md") and "-p" in command.script_parts:
        return "mkdir"
    if command.is_cmd and command.name in TRANSLATORS and command.output:
        return command.name
    return None


def match(command):
    return _target(command) is not None


def get_new_command(command):
    target = _target(command)
    ps = command.is_powershell
    segments = split_segments(command)
    changed = False
    for i in range(0, len(segments), 2):
        seg = segments[i]
        words = split_command(seg)
        if not words or words[0].lower() != target:
            continue
        flags, pos = parse_unix_args(words[1:])
        new = TRANSLATORS[target](flags, pos, ps)
        if new:
            lead = seg[: len(seg) - len(seg.lstrip())]
            segments[i] = lead + new
            changed = True
    return "".join(segments) if changed else []
