"""Typo evaluation for command-not-found suggestions.

Generates single-mistake typos of commonly typed commands and checks whether
oops' first suggestion is the command that was meant, against a snapshot of a
stock Windows PowerShell 5.1 machine (tests/data/ps51_commands.tsv, made by
scripts/snapshot_commands.ps1) plus common developer programs
(tests/data/dev_programs.txt).

    python tests/typo_eval.py            # summary
    python tests/typo_eval.py --misses   # also list every wrong first pick

Takes a couple of minutes, so it isn't part of the pytest run. Results when
PowerShell abbreviation aliases were first demoted (Dec 2026), as the share of
typos whose first suggestion was right:

                 no demotion   all aliases   all but compatibility aliases (shipped)
    programs        96.4%         97.9%         97.4%
    cmdlets         99.3%         99.3%         99.3%
    aliases         87.0%         84.1%         88.5%
    all typos       96.6%         96.7%         97.2%
"""
from __future__ import annotations

import os
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterator, List, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
os.environ.setdefault("OOPS_CONFIG_DIR", str(HERE / "_no_config"))

from oops.shells.powershell import COMPATIBILITY_ALIASES  # noqa: E402
from oops.utils import get_close_matches  # noqa: E402

# What people actually type, across every kind of command.
TARGETS = [
    # programs
    "git", "npm", "node", "python", "pip", "docker", "code", "winget", "dotnet", "cargo",
    "go", "java", "kubectl", "ssh", "curl", "choco", "yarn", "make", "terraform", "az",
    "gh", "wsl", "ping", "ipconfig", "notepad", "where", "tree", "tasklist", "taskkill",
    "whoami", "robocopy", "xcopy", "netstat", "explorer",
    # cmdlets
    "Get-ChildItem", "Set-Location", "Get-Content", "Set-Content", "Select-String",
    "Get-Process", "Stop-Process", "Remove-Item", "Copy-Item", "Move-Item", "New-Item",
    "Test-Path", "Invoke-WebRequest", "Get-Help", "Where-Object", "ForEach-Object",
    "Select-Object", "Get-Service", "Start-Process", "Write-Host", "Get-Command",
    "Out-File", "Get-Item", "Import-Module", "Get-Location",
    # aliases and functions typed as-is
    "ls", "cd", "cat", "cp", "mv", "rm", "dir", "echo", "cls", "pwd", "mkdir", "gci",
    "iwr", "irm", "sls", "man", "ps", "kill", "sort", "type", "clear", "start", "help",
]

QWERTY = ["1234567890-", "qwertyuiop", "asdfghjkl", "zxcvbnm"]


def _neighbours() -> Dict[str, str]:
    pos = {c: (r, i) for r, row in enumerate(QWERTY) for i, c in enumerate(row)}
    out = {}
    for c, (r, i) in pos.items():
        out[c] = "".join(d for d, (r2, i2) in pos.items()
                         if d != c and abs(r - r2) <= 1 and abs(i - i2) <= 1)
    return out


NEAR = _neighbours()


def typos(word: str) -> Iterator[Tuple[str, str]]:
    """(kind of mistake, typo) for every single-mistake variant of ``word``."""
    w = word.lower()
    for i in range(len(w) - 1):
        if w[i] != w[i + 1]:
            yield "swap", w[:i] + w[i + 1] + w[i] + w[i + 2:]
    for i in range(len(w)):
        yield "drop", w[:i] + w[i + 1:]
        for c in NEAR.get(w[i], ""):
            yield "wrong key", w[:i] + c + w[i + 1:]
            yield "extra key", w[:i] + c + w[i:]
            yield "extra key", w[:i + 1] + c + w[i + 1:]


def load_corpus(definitions: Dict[str, str] = None) -> Dict[str, str]:
    """name -> kind (Alias, Function, Cmdlet, Application). Pass a dict as
    ``definitions`` to also collect alias name -> the command it runs."""
    kinds: Dict[str, str] = {}
    for line in (HERE / "data" / "ps51_commands.tsv").read_text(encoding="utf-8-sig").splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            kinds.setdefault(parts[1].strip(), parts[0])
            if definitions is not None and len(parts) == 3:
                definitions[parts[1].strip()] = parts[2].strip()
    for line in (HERE / "data" / "dev_programs.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            kinds.setdefault(line, "Application")
    return kinds


def cases(kinds: Dict[str, str]) -> List[Tuple[str, str, str]]:
    """(typo, intended command, kind of mistake), deduplicated."""
    known = {k.lower() for k in kinds}
    seen, out = set(), []
    for target in TARGETS:
        for mistake, typo in typos(target):
            if len(typo) < 2 or typo in known or (typo, target) in seen:
                continue  # a real command never reaches command-not-found
            seen.add((typo, target))
            out.append((typo, target, mistake))
    return out


def evaluate(rank=None, show_misses: bool = False) -> float:
    """Top-1 accuracy. ``rank(typo, names, kinds) -> best name`` overrides oops' ranking."""
    kinds = load_corpus()
    names = list(kinds)
    # Same rule as PowerShell.demoted_commands().
    demote = {n for n, k in kinds.items()
              if k == "Alias" and n.lower() not in COMPATIBILITY_ALIASES}
    kind_of = {n.lower(): k for n, k in kinds.items()}
    hits, totals = Counter(), Counter()
    misses = defaultdict(list)
    for typo, target, mistake in cases(kinds):
        if rank:
            best = rank(typo, names, kinds)
        else:
            top = get_close_matches(typo, names, n=1, demote=demote)
            best = top[0] if top else None
        group = kind_of.get(target.lower(), "?")
        totals[group] += 1
        totals["all"] += 1
        if best and best.lower() == target.lower():
            hits[group] += 1
            hits["all"] += 1
        else:
            misses[target].append(f"{typo}->{best}")
    if show_misses:
        for target, lst in sorted(misses.items()):
            print(f"  {target}: {', '.join(lst)}")
    for group in ("Application", "Cmdlet", "Alias", "Function", "all"):
        if totals[group]:
            print(f"  {group:<12} {hits[group]:>5}/{totals[group]:<5} "
                  f"{100 * hits[group] / totals[group]:5.1f}%")
    return hits["all"] / totals["all"]


if __name__ == "__main__":
    evaluate(show_misses="--misses" in sys.argv)
