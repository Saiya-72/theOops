import json
import os
import shutil
import subprocess
import sys

import pytest

from conftest import CMD_NOT_FOUND, PS7_NOT_FOUND
from oops.cli import main
from oops.shells.cmd import Cmd
from oops.shells.powershell import PowerShell

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(*args, env=None):
    e = dict(os.environ, **(env or {}))
    return subprocess.run([sys.executable, "-m", "oops", *args], cwd=ROOT, env=e,
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)


def test_end_to_end_stdout():
    res = run("--shell", "powershell", "-y", "--command", "which git",
              "--output", PS7_NOT_FOUND.format("which"))
    assert res.returncode == 0, res.stderr
    assert res.stdout.strip() == "Get-Command git"


def test_env_handoff_and_out_file(tmp_path):
    out = tmp_path / "fix.txt"
    res = run("--shell", "powershell", "-y", "--out-file", str(out),
              env={"OOPS_COMMAND": "touch notes.md", "OOPS_OUTPUT": PS7_NOT_FOUND.format("touch")})
    assert res.returncode == 0, res.stderr
    assert out.read_text(encoding="utf-8") == "New-Item -ItemType File -Path notes.md"
    assert res.stdout == ""


def test_cmd_out_file_is_batch(tmp_path):
    out = tmp_path / "fix.cmd"
    res = run("--shell", "cmd", "-y", "--out-file", str(out), "--command", "which git",
              "--output", CMD_NOT_FOUND.format("which"))
    assert res.returncode == 0, res.stderr
    assert out.read_bytes() == b"@where git\r\n"


def test_no_fix_exit_code_and_stale_file_removed(tmp_path):
    out = tmp_path / "fix.cmd"
    out.write_text("@echo stale")
    res = run("--shell", "cmd", "-y", "--out-file", str(out), "--command", "echo hi",
              "--output", "hi")
    assert res.returncode == 1
    assert not out.exists()


def test_rerun_blocklist_is_respected(monkeypatch):
    from oops import cli
    called = []
    monkeypatch.setattr(PowerShell, "rerun", lambda self, s, t: called.append(s) or "")
    cli._rerun(PowerShell(), "Remove-Item -Recurse C:\\important")
    cli._rerun(PowerShell(), "rm -rf build")
    assert called == []
    cli._rerun(PowerShell(), "git brnch")
    assert called == ["git brnch"]


def test_batch_for_loop_escaping():
    assert Cmd.to_batch("for %i in (*.txt) do echo %i %PATH%") == \
        "@for %%i in (*.txt) do echo %%i %PATH%\r\n"


def test_aliases_render(capsys):
    assert main(["--alias", "powershell", "--alias-name", "fix"]) == 0
    ps = capsys.readouterr().out
    assert "function global:fix" in ps and "-m oops --shell powershell" in ps
    assert "'^\\s*fix(\\s|$)'" in ps
    assert main(["--alias", "cmd"]) == 0
    macro = capsys.readouterr().out
    assert macro.startswith('oops="') and "$T" in macro and ">" not in macro


def test_ps_alias_braces_balanced():
    text = PowerShell().app_alias("oops", "C:\\Py\\python.exe")
    assert text.count("{") == text.count("}")
    assert text.count("(") == text.count(")")


def test_user_rule_and_settings(tmp_path, monkeypatch):
    rules_dir = tmp_path / "rules"
    rules_dir.mkdir()
    (rules_dir / "my_rule.py").write_text(
        "def match(c): return c.script == 'deploy'\n"
        "def get_new_command(c): return 'deploy --prod'\n"
        "requires_output = False\npriority = 1\n")
    (tmp_path / "settings.json").write_text(json.dumps({"exclude_rules": ["did_you_mean"]}))
    res = run("--shell", "powershell", "-y", "--no-rerun", "--command", "deploy",
              env={"OOPS_CONFIG_DIR": str(tmp_path)})
    assert res.stdout.strip() == "deploy --prod", res.stderr
    listed = run("--list-rules", env={"OOPS_CONFIG_DIR": str(tmp_path)}).stdout
    assert "my_rule" in listed and "did_you_mean" not in listed


def test_broken_user_rule_is_ignored(tmp_path):
    rules_dir = tmp_path / "rules"
    rules_dir.mkdir()
    (rules_dir / "broken.py").write_text("raise RuntimeError('boom')\n")
    (rules_dir / "crashy.py").write_text(
        "def match(c): raise ValueError\ndef get_new_command(c): return 'x'\n")
    res = run("--shell", "powershell", "-y", "--command", "which git",
              "--output", PS7_NOT_FOUND.format("which"), env={"OOPS_CONFIG_DIR": str(tmp_path)})
    assert res.stdout.strip() == "Get-Command git", res.stderr


def test_rerun_that_cannot_start_says_so(monkeypatch, capsys):
    from oops import cli
    monkeypatch.setattr(PowerShell, "rerun", lambda self, s, t: None)
    assert cli._rerun(PowerShell(), "gti status") == ""
    assert "couldn't re-run" in capsys.readouterr().err


def test_powershell_found_when_not_on_path(tmp_path, monkeypatch):
    from oops.shells import powershell
    exe = tmp_path / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    monkeypatch.delenv("OOPS_SHELL_EXE", raising=False)
    monkeypatch.setenv("SystemRoot", str(tmp_path))
    monkeypatch.setattr(powershell, "which", lambda name: None)
    assert PowerShell().exe == str(exe)


def test_non_ascii_python_path_is_ascii_safe():
    from oops.shells.powershell import ps_literal
    assert ps_literal("C:\\Py\\python.exe") == "'C:\\Py\\python.exe'"
    assert ps_literal("C:\\Users\\Jos\u00e9\\py.exe") == '"C:\\Users\\Jos$([char]0x00E9)\\py.exe"'
    text = PowerShell().app_alias("oops", "C:\\Users\\Jos\u00e9\\python.exe")
    assert text.isascii()


@pytest.mark.skipif(shutil.which("sh") is None, reason="needs a POSIX sh on PATH")
def test_rerun_captures_output_and_times_out():
    import time
    from oops.shells.base import Shell

    class Sh(Shell):
        def rerun_argv(self, script):
            return ["sh", "-c", script]

    assert Sh().rerun("echo out; echo err 1>&2", 5).split() == ["out", "err"]
    start = time.time()
    assert Sh().rerun("echo early; sleep 30", 1).strip() == "early"
    assert time.time() - start < 5


def test_install_powershell_profiles(tmp_path, monkeypatch):
    monkeypatch.setattr(PowerShell, "_documents_dir", staticmethod(lambda: tmp_path))
    msg = PowerShell().install("oops", "C:\\Py\\python.exe")
    p51 = tmp_path / "WindowsPowerShell" / "profile.ps1"
    p7 = tmp_path / "PowerShell" / "profile.ps1"
    assert p51.read_bytes().startswith(b"\xef\xbb\xbf")
    assert "-m oops --alias powershell" in p7.read_text(encoding="utf-8-sig")
    assert "Already installed" in PowerShell().install("oops", "C:\\Py\\python.exe")
    assert p51.read_text(encoding="utf-8-sig").count(">>> oops >>>") == 1
