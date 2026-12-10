"""Helpers shared by rules: tokenizing, fuzzy matching, executable discovery."""
from __future__ import annotations

import difflib
import functools
import os
import re
import shlex
from typing import Iterable, List, Optional, Sequence

WINDOWS = os.name == "nt"


def split_command(script: str) -> List[str]:
    """Split a Windows command line into words, keeping quotes intact.

    Windows shells don't treat backslash as an escape, so non-POSIX shlex is
    the closest standard-library match. Falls back to whitespace split on
    unbalanced quotes.
    """
    lexer = shlex.shlex(script, posix=False)
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        return list(lexer)
    except ValueError:
        return script.split()


def quote(arg: str, shell: str = "powershell") -> str:
    if arg and not re.search(r"[\s\"'&|<>^;(){}$`]", arg):
        return arg
    if shell == "powershell":
        return "'" + arg.replace("'", "''") + "'"
    return '"' + arg.replace('"', '""') + '"'


def get_closest(word: str, possibilities: Iterable[str], cutoff: float = 0.6,
                fallback_to_first: bool = False) -> Optional[str]:
    matches = get_close_matches(word, possibilities, n=1, cutoff=cutoff)
    if matches:
        return matches[0]
    if fallback_to_first:
        possibilities = list(possibilities)
        return possibilities[0] if possibilities else None
    return None


def get_close_matches(word: str, possibilities: Iterable[str], n: Optional[int] = None,
                      cutoff: float = 0.6, demote: Iterable[str] = ()) -> List[str]:
    """Case-insensitive fuzzy matching that returns the original casing.

    difflib decides what counts as "close" (``cutoff``), but its ratio ranks
    typos badly: ``gti`` scores 0.80 against the alias ``gi`` and only 0.67
    against ``git``. So every hit above the cutoff is re-ranked by
    ``_rank_key``. Names in ``demote`` lose ties to equally close names.
    """
    from .conf import settings

    n = n or settings.num_close_matches
    by_lower = {}
    for p in possibilities:
        by_lower.setdefault(p.lower(), p)
    w = word.lower()
    demoted = {d.lower() for d in demote}
    hits = difflib.get_close_matches(w, list(by_lower), n=len(by_lower) or 1, cutoff=cutoff)
    hits.sort(key=lambda h: _rank_key(w, h, h in demoted))
    return [by_lower[h] for h in hits[:n]]


def _rank_key(word: str, hit: str, demoted: bool = False) -> tuple:
    """Fewest mistakes first (a swap counts as one); then, among equally close
    names, ones using exactly the typed letters; then names not demoted;
    then difflib's ratio."""
    return (_typo_distance(word, hit), sorted(hit) != sorted(word), demoted,
            -difflib.SequenceMatcher(None, word, hit).ratio())


def _typo_distance(a: str, b: str) -> int:
    """Optimal-string-alignment distance: insert/delete/substitute/swap = 1."""
    prev2: List[int] = []
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = a[i - 1] != b[j - 1]
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
    return prev[-1]


def replace_argument(script: str, old: str, new: str) -> str:
    """Replace the first whole-word occurrence of ``old`` in a script."""
    pattern = r"(?<![\w-]){}(?![\w-])".format(re.escape(old))
    m = re.search(pattern, script)
    if not m:
        return script.replace(old, new, 1)
    return script[: m.start()] + new + script[m.end():]


def replace_first_word(script: str, new: str) -> str:
    parts = script.lstrip().split(None, 1)
    return new + (" " + parts[1] if len(parts) > 1 else "")


def rest_of(script: str) -> str:
    parts = script.strip().split(None, 1)
    return parts[1] if len(parts) > 1 else ""


@functools.lru_cache(maxsize=1)
def get_all_executables() -> List[str]:
    """Names (without extension) of every executable on PATH."""
    exts = {e.lower() for e in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(";") if e}
    names = set()
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        try:
            entries = os.scandir(directory)
        except OSError:
            continue
        with entries:
            for entry in entries:
                stem, ext = os.path.splitext(entry.name)
                if WINDOWS:
                    if ext.lower() in exts:
                        names.add(stem)
                else:  # lets the test-suite run on Linux/macOS
                    try:
                        if entry.is_file() and os.access(entry.path, os.X_OK):
                            names.add(entry.name)
                    except OSError:
                        pass
    return sorted(names)


def which(name: str) -> Optional[str]:
    import shutil

    return shutil.which(name)


def first_match(patterns: Sequence[str], text: str, flags: int = re.I) -> Optional[re.Match]:
    for p in patterns:
        m = re.search(p, text, flags)
        if m:
            return m
    return None
