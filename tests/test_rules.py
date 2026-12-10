import os

import pytest

from conftest import CMD_NOT_FOUND, PS51_NOT_FOUND, PS7_NOT_FOUND
from oops import helpers


@pytest.fixture(autouse=True)
def fake_commands(monkeypatch):
    """Deterministic 'installed programs' instead of whatever is on this machine's PATH."""
    # Includes short PowerShell aliases (gi, gci, gc, gu) as on a real machine: they
    # out-score "git" for "gti" under plain difflib ratio. cd is a compatibility
    # alias, so unlike the others it isn't demoted.
    known = ["git", "gi", "gci", "gc", "gu", "cd", "cmd", "Get-ChildItem", "Get-Content",
             "Get-Process", "npm", "node", "docker", "python", "code", "winget", "ipconfig",
             "where", "dir"]
    for name in ("powershell", "cmd"):
        monkeypatch.setattr(helpers.shell_for(name), "known_commands", lambda: known)
    monkeypatch.setattr(helpers.shell_for("powershell"), "demoted_commands",
                        lambda: {"gi", "gci", "gc", "gu"})
    monkeypatch.setattr(helpers.shell_for("powershell"), "parameters_of",
                        lambda c: ["Path", "LiteralPath", "Filter", "Include", "Exclude",
                                   "Recurse", "Depth", "Force", "Name", "File", "Directory"])
    yield


# --- command not found ------------------------------------------------------
@pytest.mark.parametrize("template", [PS51_NOT_FOUND, PS7_NOT_FOUND])
def test_typo_powershell(fix, template):
    assert fix("gti status", template.format("gti"))[0] == "git status"


def test_typo_cmd(fix):
    assert fix("gti push", CMD_NOT_FOUND.format("gti"), "cmd")[0] == "git push"


def test_program_beats_equally_close_abbreviation_alias(fix):
    # "gut" is one key away from both git and the alias gu (Get-Unique).
    assert fix("gut status", PS7_NOT_FOUND.format("gut"))[0] == "git status"


def test_compatibility_alias_is_not_demoted(fix):
    # "cdd" is one key away from both cd and cmd; cd is what people type.
    assert fix("cdd src", PS7_NOT_FOUND.format("cdd"))[0] == "cd src"


def test_demoted_commands_are_abbreviation_aliases_only(monkeypatch, tmp_path):
    from oops.shells import powershell
    sh = powershell.PowerShell()
    monkeypatch.setattr(powershell, "cache_dir", lambda: tmp_path)
    monkeypatch.setattr(powershell, "WINDOWS", True)
    monkeypatch.setattr(sh, "_query", lambda *a, **k: (
        "Alias\tgi\nAlias\tls\nAlias\tCD\nCmdlet\tGet-Item\nFunction\tmkdir\n"))
    assert sh.demoted_commands() == {"gi"}
    assert {"gi", "ls", "CD", "Get-Item", "mkdir"} <= set(sh.known_commands())


def test_cmdlet_typo_keeps_args(fix):
    out = PS7_NOT_FOUND.format("Get-ChildIten")
    assert fix("Get-ChildIten -Recurse src", out)[0] == "Get-ChildItem -Recurse src"


# --- unix habits -------------------------------------------------------------
def test_ls_la_powershell(fix):
    out = "Get-ChildItem: A parameter cannot be found that matches parameter name 'la'."
    assert fix("ls -la", out)[0] == "Get-ChildItem -Force"


def test_ls_cmd(fix):
    assert fix("ls -la src/app", CMD_NOT_FOUND.format("ls"), "cmd")[0] == "dir src\\app /a"


def test_rm_rf(fix):
    ps = "Remove-Item: A parameter cannot be found that matches parameter name 'rf'."
    assert fix("rm -rf build dist", ps)[0] == "Remove-Item build,dist -Recurse -Force"
    assert fix("rm -rf build", CMD_NOT_FOUND.format("rm"), "cmd")[0] == "rmdir /s /q build"


def test_grep_in_pipeline(fix):
    out = PS7_NOT_FOUND.format("grep")
    assert fix("Get-Process | grep -i code", out)[0] == "Get-Process | Select-String -Pattern 'code'"
    assert fix("tasklist | grep -i code", CMD_NOT_FOUND.format("grep"), "cmd")[0] == \
        'tasklist | findstr /i /c:"code"'


def test_grep_recursive(fix):
    assert fix("grep -rn TODO src", PS7_NOT_FOUND.format("grep"))[0] == \
        "Get-ChildItem src -Recurse -File | Select-String -Pattern 'TODO' -CaseSensitive"


def test_touch(fix):
    assert fix("touch a.txt", PS7_NOT_FOUND.format("touch"))[0] == "New-Item -ItemType File -Path a.txt"
    assert fix("touch a.txt b.txt", CMD_NOT_FOUND.format("touch"), "cmd")[0] == \
        "type nul >> a.txt & type nul >> b.txt"


def test_which_export(fix):
    assert fix("which node", PS7_NOT_FOUND.format("which"))[0] == "Get-Command node"
    assert fix("which node", CMD_NOT_FOUND.format("which"), "cmd")[0] == "where node"
    assert fix("export API_KEY=abc", PS7_NOT_FOUND.format("export"))[0] == "$env:API_KEY = 'abc'"
    assert fix("export API_KEY=abc", CMD_NOT_FOUND.format("export"), "cmd")[0] == "set API_KEY=abc"


def test_kill_and_tail(fix):
    assert fix("kill -9 1234", CMD_NOT_FOUND.format("kill"), "cmd")[0] == "taskkill /F /PID 1234"
    assert fix("tail -f app.log", PS7_NOT_FOUND.format("tail"))[0] == \
        "Get-Content app.log -Tail 10 -Wait"


# --- PowerShell specifics -----------------------------------------------------
def test_param_typo(fix):
    out = "Get-ChildItem: A parameter cannot be found that matches parameter name 'Recrse'."
    assert fix("Get-ChildItem -Recrse -Filter *.py", out)[0] == "Get-ChildItem -Recurse -Filter *.py"


def test_script_in_cwd(fix, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "build.ps1").write_text("")
    assert fix("build.ps1 -Release", PS7_NOT_FOUND.format("build.ps1"))[0] == ".\\build.ps1 -Release"


def test_execution_policy_npm_shim(fix):
    out = ("File C:\\Program Files\\nodejs\\npm.ps1 cannot be loaded because running scripts is "
           "disabled on this system. For more information, see about_Execution_Policies at "
           "https:/go.microsoft.com/fwlink/?LinkID=135170.\n[UnauthorizedAccess]")
    fixes = fix("npm install", out)
    assert fixes[0] == "npm.cmd install"
    assert any(f.startswith("Set-ExecutionPolicy -Scope CurrentUser") for f in fixes)
    assert not any("RunAs" in f or "sudo" in f for f in fixes)  # not an elevation problem


def test_execution_policy_script(fix):
    out = "File C:\\x\\setup.ps1 cannot be loaded because running scripts is disabled on this system."
    assert "-ExecutionPolicy Bypass -File .\\setup.ps1 -Dev" in fix(".\\setup.ps1 -Dev", out)[0]


def test_and_and_ps51(fix):
    out = ("At line:1 char:9\n+ git add . && git commit -m 'x'\n"
           "The token '&&' is not a valid statement separator in this version.")
    assert fix("git add . && git commit -m 'a && b'", out)[0] == \
        "git add .; if ($?) { git commit -m 'a && b' }"


def test_cmd_switches_in_powershell(fix):
    out = "Get-ChildItem: Second path fragment must not be a drive or UNC name."
    assert fix("dir /s *.log", out)[0] == "cmd /c dir /s *.log"


# --- cmd specifics ----------------------------------------------------------------
def test_cmdlet_in_cmd(fix):
    assert fix('Get-Process -Name "code"', CMD_NOT_FOUND.format("Get-Process"), "cmd")[0] == \
        'powershell -NoProfile -Command "Get-Process -Name \\"code\\""'


def test_forward_slash(fix):
    assert fix("dir src/app", "Invalid switch - \"app\".", "cmd")[0] == "dir src\\app"
    assert fix("./build.bat", CMD_NOT_FOUND.format("."), "cmd")[0] == ".\\build.bat"


# --- elevation --------------------------------------------------------------------
def test_access_denied(fix, monkeypatch):
    monkeypatch.setattr("oops.shells.base.which", lambda n: "C:\\gsudo.exe" if n == "gsudo" else None)
    assert fix("net stop spooler", "System error 5 has occurred.\n\nAccess is denied.", "cmd")[0] == \
        "gsudo net stop spooler"


def test_access_denied_fallback_ps(fix, monkeypatch):
    monkeypatch.setattr("oops.shells.base.which", lambda n: None)
    out = "Stop-Service: Service 'Print Spooler (spooler)' cannot be stopped... Access is denied."
    new = fix("Stop-Service spooler", out)[0]
    assert new.startswith("Start-Process") and "-Verb RunAs" in new
    assert new.endswith("# as admin: Stop-Service spooler")


def test_sudo(fix, monkeypatch):
    monkeypatch.setattr("oops.shells.base.which", lambda n: "x" if n == "gsudo" else None)
    assert fix("sudo choco install git", PS7_NOT_FOUND.format("sudo"))[0] == "gsudo choco install git"


# --- python -------------------------------------------------------------------------
def test_python_launcher(fix):
    assert fix("python3 app.py", CMD_NOT_FOUND.format("python3"), "cmd")[0] == "py -3 app.py"
    assert fix("pip install requests", PS7_NOT_FOUND.format("pip"))[0] == "py -m pip install requests"
    stub = "Python was not found; run without arguments to install from the Microsoft Store, or disable this shortcut from Settings > Manage App Execution Aliases."
    assert fix("python app.py", stub)[0] == "py app.py"


# --- git / npm / generic ----------------------------------------------------------
def test_git_not_command(fix):
    out = ("git: 'stats' is not a git command. See 'git --help'.\n\n"
           "The most similar commands are\n\tstatus\n\tstash\n")
    assert fix("git stats -s", out)[:2] == ["git status -s", "git stash -s"]


def test_git_push_upstream(fix):
    out = ("fatal: The current branch feature/login has no upstream branch.\n"
           "To push the current branch and set the remote as upstream, use\n\n"
           "    git push --set-upstream origin feature/login\n")
    assert fix("git push --force-with-lease", out)[0] == \
        "git push --set-upstream origin feature/login --force-with-lease"


def test_git_pull_no_upstream(fix, monkeypatch):
    monkeypatch.setenv("OOPS_PS_VERSION", "5.1.22621.4111")
    out = ("There is no tracking information for the current branch.\n"
           "If you wish to set tracking information for this branch you can do so with:\n\n"
           "    git branch --set-upstream-to=origin/<branch> main\n")
    fixes = fix("git pull", out)
    assert fixes[0] == "git pull origin main"
    assert fixes[1] == "git branch --set-upstream-to=origin/main main; if ($?) { git pull }"


def test_git_checkout_missing_branch(fix, monkeypatch):
    out = "error: pathspec 'feture' did not match any file(s) known to git"
    assert "git checkout -b feture" in fix("git checkout feture", out)
    assert "git switch -c feture" in fix("git switch feture", "fatal: invalid reference: feture")


def test_npm_unknown(fix):
    out = 'Unknown command: "isntall"\n\nDid you mean this?\n    npm install # Install a package\n'
    assert fix("npm isntall express", out)[0] == "npm install express"


def test_generic_did_you_mean(fix):
    out = "error: no such command: `buidl`\n\n\tDid you mean `build`?\n"
    assert fix("cargo buidl --release", out)[0] == "cargo build --release"


def test_winget(fix):
    assert fix("winget isntall git", "Unrecognized command: 'isntall'")[0] == "winget install git"
    assert fix("winget install vscod", "No package found matching input criteria.")[0] == \
        "winget search vscod"


# --- cd ------------------------------------------------------------------------------
def test_cd_typo(fix, tmp_path, monkeypatch):
    (tmp_path / "Documents" / "projects").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    out = "Set-Location: Cannot find path 'C:\\x\\Documnets\\projcts' because it does not exist."
    assert fix("cd Documnets/projcts", out)[0] == "cd Documents\\projects"
    assert fix("cd /d Documnets\\projcts", "The system cannot find the path specified.", "cmd")[0] == \
        "cd /d Documents\\projects"


def test_cd_mkdir(fix, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OOPS_PS_VERSION", "7.4.6")
    out = "Set-Location: Cannot find path 'C:\\x\\newproj' because it does not exist."
    assert "New-Item -ItemType Directory -Force -Path newproj | Out-Null && cd newproj" in \
        fix("cd newproj", out)
    assert "mkdir newproj && cd newproj" in \
        fix("cd newproj", "The system cannot find the path specified.", "cmd")


# --- robustness ---------------------------------------------------------------------
def test_no_fix_for_success(fix):
    assert fix("git status", "On branch main\nnothing to commit, working tree clean") == []


def test_shell_scoping(rule):
    assert rule("powershell_and_and", "a && b", "The token '&&' is not a valid statement "
                "separator in this version.", shell="cmd") is None
