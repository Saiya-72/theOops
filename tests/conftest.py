import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["OOPS_CONFIG_DIR"] = os.path.join(os.path.dirname(__file__), "_no_config")

from oops.corrector import get_corrected_commands, get_rules  # noqa: E402
from oops.types import Command  # noqa: E402

PS51_NOT_FOUND = ("{0} : The term '{0}' is not recognized as the name of a cmdlet, function, "
                  "script file, or operable program. Check the spelling of the name, or if a "
                  "path was included, verify that the path is correct and try again.\n"
                  "[CommandNotFoundException]")
PS7_NOT_FOUND = ("{0}: The term '{0}' is not recognized as a name of a cmdlet, function, "
                 "script file, or executable program.\nCheck the spelling of the name, or if a "
                 "path was included, verify that the path is correct and try again.")
CMD_NOT_FOUND = "'{0}' is not recognized as an internal or external command,\noperable program or batch file."


@pytest.fixture(scope="session")
def rules():
    return get_rules()


@pytest.fixture
def fix(rules):
    def _fix(script, output, shell="powershell"):
        return [c.script for c in get_corrected_commands(Command(script, output, shell), rules)]
    return _fix


@pytest.fixture
def rule(rules):
    by_name = {r.name: r for r in rules}

    def _rule(name, script, output, shell="powershell"):
        r = by_name[name]
        cmd = Command(script, output, shell)
        if not r.is_match(cmd):
            return None
        return [c.script for c in r.get_corrected_commands(cmd)]
    return _rule
