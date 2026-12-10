"""Windows PowerShell 5.1 and PowerShell 7+ support."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional, Set

from ..conf import cache_dir
from ..utils import WINDOWS, which
from .base import Shell

# Used when PowerShell can't be queried (and in tests). Not exhaustive.
FALLBACK_COMMANDS = [
    "Get-ChildItem", "Set-Location", "Get-Location", "Push-Location", "Pop-Location",
    "Get-Content", "Set-Content", "Add-Content", "Clear-Content", "Out-File",
    "New-Item", "Remove-Item", "Copy-Item", "Move-Item", "Rename-Item", "Get-Item",
    "Test-Path", "Resolve-Path", "Join-Path", "Split-Path", "Select-String",
    "Get-Process", "Stop-Process", "Start-Process", "Get-Service", "Start-Service",
    "Stop-Service", "Restart-Service", "Get-Command", "Get-Help", "Get-Member",
    "Select-Object", "Where-Object", "ForEach-Object", "Sort-Object", "Group-Object",
    "Measure-Object", "Format-Table", "Format-List", "Write-Host", "Write-Output",
    "Invoke-WebRequest", "Invoke-RestMethod", "Invoke-Expression", "Get-History",
    "Clear-Host", "Get-Alias", "Set-Alias", "Get-Variable", "Set-Variable",
    "Get-Date", "Start-Sleep", "Import-Module", "Get-Module", "Install-Module",
    "Expand-Archive", "Compress-Archive", "Get-NetIPAddress", "Test-NetConnection",
    "Get-ExecutionPolicy", "Set-ExecutionPolicy", "ConvertTo-Json", "ConvertFrom-Json",
    "Export-Csv", "Import-Csv", "Get-FileHash", "Get-ItemProperty", "Set-ItemProperty",
    # common aliases
    "ls", "dir", "cd", "cat", "cp", "mv", "rm", "pwd", "ps", "kill", "echo", "cls",
    "clear", "gci", "gc", "gi", "ni", "ri", "sl", "sls", "iwr", "irm", "iex", "where",
    "sort", "select", "foreach", "type", "copy", "move", "del", "md", "rd", "mkdir",
]

COMMON_PARAMETERS = ["Verbose", "Debug", "ErrorAction", "WarningAction", "InformationAction",
                     "ErrorVariable", "WarningVariable", "InformationVariable",
                     "OutVariable", "OutBuffer", "PipelineVariable", "WhatIf", "Confirm"]


def ps_literal(s: str) -> str:
    """A PowerShell string literal that is pure ASCII.

    Windows PowerShell 5.1 decodes native-command output and BOM-less profiles with legacy
    code pages, so a path like C:\\Users\\Jos\u00e9 must not travel as raw bytes.
    """
    if s.isascii():
        return "'" + s.replace("'", "''") + "'"
    out = []
    for ch in s:
        if not ch.isascii():
            out.append(f"$([char]0x{ord(ch):04X})")
        elif ch in '"$`':
            out.append("`" + ch)
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


# Aliases PowerShell defines so Unix and cmd habits work (about_Aliases). People
# type these as commands in their own right, so they compete on equal terms.
COMPATIBILITY_ALIASES = frozenset(
    "cat cd chdir clear cls copy cp curl del diff dir echo erase h history kill lp ls man md "
    "mount move mv popd ps pushd pwd r rd ren rm rmdir set sleep sort start tee type wget "
    "where write".split())


def _builtin_powershell() -> Optional[str]:
    """Windows PowerShell 5.1's fixed location, for when PATH has been trimmed."""
    root = os.environ.get("SystemRoot") or os.environ.get("windir")
    if not root:
        return None
    path = os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    return path if os.path.isfile(path) else None


class PowerShell(Shell):
    name = "powershell"
    friendly_name = "PowerShell"

    @property
    def exe(self) -> str:
        return (os.environ.get("OOPS_SHELL_EXE")
                or which("pwsh") or which("powershell") or _builtin_powershell() or "powershell")

    @property
    def version(self) -> tuple:
        raw = os.environ.get("OOPS_PS_VERSION", "")
        try:
            return tuple(int(p) for p in raw.split(".")[:2])
        except ValueError:
            return ()

    @property
    def is_legacy(self) -> bool:
        """Windows PowerShell 5.1 (no &&, ||, ternaries...)."""
        v = self.version
        if v:
            return v[0] < 7
        return os.path.basename(self.exe).lower().startswith("powershell")

    def rerun_argv(self, script: str):
        prelude = "$ProgressPreference='SilentlyContinue';"
        return [self.exe, "-NoLogo", "-NoProfile", "-NonInteractive",
                "-EncodedCommand", self.encode_ps(prelude + script)]

    def _query(self, ps_script: str, timeout: float = 8) -> Optional[str]:
        try:
            res = subprocess.run(
                [self.exe, "-NoLogo", "-NoProfile", "-NonInteractive",
                 "-EncodedCommand", self.encode_ps(ps_script)],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return self.decode(res.stdout) if res.returncode == 0 else None

    def known_commands(self) -> List[str]:
        return sorted(set(super().known_commands()) | set(self._ps_commands()["names"]))

    def demoted_commands(self) -> Set[str]:
        """PowerShell's own abbreviations (gi, gc, gps...): a typo that is
        equally close to one of these and to a real program means the program."""
        return {a for a in self._ps_commands()["aliases"] if a.lower() not in COMPATIBILITY_ALIASES}

    def _ps_commands(self) -> Dict[str, List[str]]:
        fallback = {"names": list(FALLBACK_COMMANDS), "aliases": []}
        if not WINDOWS and not which(self.exe):
            return fallback
        key = hashlib.sha1(self.exe.encode()).hexdigest()[:10]
        cache = cache_dir() / f"ps-commands-v2-{key}.json"
        try:
            if cache.exists() and time.time() - cache.stat().st_mtime < 24 * 3600:
                data = json.loads(cache.read_text(encoding="utf-8"))
                if isinstance(data, dict) and {"names", "aliases"} <= set(data):
                    return data
        except (OSError, ValueError):
            pass
        out = self._query("Get-Command -CommandType Alias,Function,Cmdlet -ErrorAction "
                          "SilentlyContinue | ForEach-Object { \"$($_.CommandType)`t$($_.Name)\" }",
                          timeout=20)
        data: Dict[str, List[str]] = {"names": [], "aliases": []}
        for line in (out or "").splitlines():
            kind, _, name = line.strip().partition("\t")
            if name:
                data["names"].append(name)
                if kind == "Alias":
                    data["aliases"].append(name)
        if not data["names"]:
            return fallback
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(data), encoding="utf-8")
        except OSError:
            pass
        return data

    def parameters_of(self, command_name: str) -> List[str]:
        safe = command_name.replace("'", "''")
        out = self._query(f"(Get-Command -Name '{safe}' -ErrorAction Stop).Parameters.Keys")
        names = [n.strip() for n in (out or "").splitlines() if n.strip()]
        return [n for n in names if n not in COMMON_PARAMETERS] + COMMON_PARAMETERS

    def and_(self, *commands: str) -> str:
        if self.is_legacy:
            first, *rest = commands
            out = first
            for c in rest:
                out = f"{out}; if ($?) {{ {c} }}"
            return out
        return " && ".join(commands)

    def _elevate_fallback(self, script: str) -> str:
        cwd = os.getcwd().replace("'", "''")
        inner = f"Set-Location -LiteralPath '{cwd}'; {script}"
        exe = os.path.basename(self.exe) or "powershell"
        return (f"Start-Process {exe} -Verb RunAs -ArgumentList "
                f"'-NoExit','-EncodedCommand','{self.encode_ps(inner)}'  # as admin: {script}")

    # ---- integration -----------------------------------------------------
    def app_alias(self, alias_name: str, python_exe: str) -> str:
        return (ALIAS_TEMPLATE.replace("__ALIAS__", alias_name)
                .replace("'__PYTHON__'", ps_literal(python_exe)))

    def install(self, alias_name: str, python_exe: str, profile: Optional[str] = None) -> str:
        """Add the hook to the CurrentUserAllHosts profile of PowerShell 5.1 and 7."""
        targets = [Path(profile)] if profile else self._profile_paths()
        if not targets:
            raise RuntimeError("Could not locate your Documents folder; "
                               "pass --profile $PROFILE explicitly.")
        marker = "# >>> oops >>>"
        block = (f"{marker}\n"
                 f"& {ps_literal(python_exe)} -m oops --alias powershell "
                 f"--alias-name {alias_name} | Out-String | Invoke-Expression\n"
                 "# <<< oops <<<\n")
        report = []
        for path in targets:
            text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
            if marker in text:
                report.append(f"Already installed in {path}")
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            # A BOM keeps Windows PowerShell 5.1 from misreading the file as ANSI.
            new_text = text + ("\n" if text and not text.endswith("\n") else "") + block
            path.write_text(new_text, encoding="utf-8-sig")
            report.append(f"Added oops to {path}")
        return "\n".join(report) + "\nOpen a new PowerShell window (or run: . $PROFILE.CurrentUserAllHosts)"

    @staticmethod
    def _documents_dir() -> Optional[Path]:
        if WINDOWS:
            try:  # follows OneDrive / folder redirection, unlike %USERPROFILE%\\Documents
                import ctypes
                from ctypes import wintypes
                buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
                if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0:  # CSIDL_PERSONAL
                    return Path(buf.value)
            except Exception:
                pass
        home = os.environ.get("USERPROFILE") or os.path.expanduser("~")
        docs = Path(home) / "Documents"
        return docs if docs.is_dir() else None

    def _profile_paths(self) -> List[Path]:
        docs = self._documents_dir()
        if docs is None:
            return []
        return [docs / "WindowsPowerShell" / "profile.ps1",   # Windows PowerShell 5.1
                docs / "PowerShell" / "profile.ps1"]          # PowerShell 7+


ALIAS_TEMPLATE = r"""
function global:__ALIAS__ {
    $oopsPython = '__PYTHON__'
    $entry = Get-History -Count 50 |
        Where-Object { $_.CommandLine -notmatch '^\s*__ALIAS__(\s|$)' } |
        Select-Object -Last 1
    if (-not $entry) { Write-Host 'oops: no previous command to fix' -ForegroundColor Yellow; return }

    # Errors raised by that exact history entry - lets oops fix it without re-running it.
    $errs = @($global:Error | Select-Object -First 20 | Where-Object {
        $_ -is [System.Management.Automation.ErrorRecord] -and
        $_.InvocationInfo -and $_.InvocationInfo.HistoryId -eq $entry.Id })
    [array]::Reverse($errs)
    $errText = ($errs | ForEach-Object { "$($_.ToString())`n[$($_.FullyQualifiedErrorId)]" }) -join "`n"

    $outFile = Join-Path ([IO.Path]::GetTempPath()) ('oops-' + [guid]::NewGuid().ToString('N') + '.txt')
    $env:OOPS_COMMAND = $entry.CommandLine
    $env:OOPS_OUTPUT = $errText
    $env:OOPS_SHELL_EXE = (Get-Process -Id $PID).Path
    $env:OOPS_PS_VERSION = $PSVersionTable.PSVersion.ToString()
    $env:OOPS_CWD = (Get-Location -PSProvider FileSystem).ProviderPath
    try {
        & $oopsPython -m oops --shell powershell --out-file $outFile @args
        $code = $LASTEXITCODE
    } finally {
        Remove-Item Env:OOPS_COMMAND, Env:OOPS_OUTPUT, Env:OOPS_SHELL_EXE, Env:OOPS_PS_VERSION, Env:OOPS_CWD -ErrorAction SilentlyContinue
        [Console]::ResetColor()
    }
    if ($code -ne 0 -or -not (Test-Path -LiteralPath $outFile)) { return }
    $fixed = [IO.File]::ReadAllText($outFile, [Text.Encoding]::UTF8).Trim()
    Remove-Item -LiteralPath $outFile -ErrorAction SilentlyContinue
    if (-not $fixed) { return }
    try { [Microsoft.PowerShell.PSConsoleReadLine]::AddToHistory($fixed) } catch { }
    try {
        $now = Get-Date
        Add-History -InputObject ([pscustomobject]@{ CommandLine = $fixed; ExecutionStatus = 'Completed'; StartExecutionTime = $now; EndExecutionTime = $now })
    } catch { }
    Invoke-Expression $fixed
}
"""
