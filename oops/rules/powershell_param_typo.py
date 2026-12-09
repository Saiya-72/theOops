"""PowerShell parameter typo:  Get-ChildItem -Recrse  ->  Get-ChildItem -Recurse"""
import re

from oops.helpers import first_word, is_param_not_found, shell_for, split_segments
from oops.utils import get_close_matches

shells = ["powershell"]
priority = 900


def _owner(command, bad):
    """First word of the pipeline segment that contains -<bad>."""
    for seg in split_segments(command)[::2]:
        if re.search(r"(?<!\S)-" + re.escape(bad) + r"(?![\w-])", seg, re.I):
            return seg, first_word(seg)
    return None, None


def match(command):
    bad = is_param_not_found(command)
    return bool(bad) and _owner(command, bad)[1] is not None


def get_new_command(command):
    bad = is_param_not_found(command)
    seg, owner = _owner(command, bad)
    params = shell_for("powershell").parameters_of(owner)
    fixes = []
    for p in get_close_matches(bad, params, cutoff=0.55):
        new_seg = re.sub(r"(?<!\S)-" + re.escape(bad) + r"(?![\w-])", "-" + p, seg, count=1,
                         flags=re.I)
        fixes.append(command.script.replace(seg, new_seg, 1))
    return fixes
