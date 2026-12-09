# oops

**Fix your last mistyped command in PowerShell and cmd.exe.** A Windows-native take on
[thefuck](https://github.com/nvbn/thefuck).

```powershell
PS> gti status
gti: The term 'gti' is not recognized as a name of a cmdlet, function, script file...
PS> oops
git status [enter / ctrl+c]
On branch main
```

```bat
C:\src> ls -la src/app
'ls' is not recognized as an internal or external command,
C:\src> oops
dir src\app /a [enter / ctrl+c]
```

## Why not just use thefuck?

thefuck is built for bash/zsh/fish. On Windows its PowerShell support is a thin wrapper
(it always re-runs your command and gets very little useful text back), there's no cmd.exe
support, and almost all of its 170 rules are for Unix tools. oops keeps thefuck's design
(a `Command`, plugin rules with `match`/`get_new_command`, ranked suggestions, an
interactive picker) and rebuilds the Windows-specific parts:

| | thefuck on Windows | oops |
|---|---|---|
| cmd.exe | not supported | doskey macro + console history API |
| How it gets the error | re-runs the command | PowerShell: reads `$Error` for that exact history entry, so most fixes need **no re-run** |
| Re-running risky commands | always | never re-runs `del`, `Remove-Item`, `format`, `taskkill`, etc. (configurable) |
| Fix runs in your session | `iex` | PowerShell: `Invoke-Expression` + adds to PSReadLine **and** `Get-History`; cmd: `call`ed batch so `cd`/`set` stick |
| Encoding | – | handles OEM code pages, UTF-8 hand-off, non-ASCII user folders |
| Rules | Unix-focused | Windows-focused (below) |

## Install

Requires Python 3.8+ (no other dependencies).

```powershell
pip install .                              # from this folder
python -m oops --install powershell        # adds one line to $PROFILE
python -m oops --install cmd               # registers a doskey macro via HKCU AutoRun
```

Open a new terminal. Use another name with `--alias-name fix` if you prefer.

Manual setup instead: in PowerShell put
`python -m oops --alias powershell | Out-String | Invoke-Expression` in `$PROFILE`; for cmd,
save `python -m oops --alias cmd` to a file and load it with `doskey /macrofile=<file>`.

## Usage

`oops` fixes the last command. Use ↑/↓ (or j/k) to choose among suggestions, Enter to run,
Ctrl+C or Esc to cancel. `oops -y` runs the top suggestion without asking.

## Rules

| Rule | Example |
|---|---|
| `command_not_found` | `gti push` → `git push`; `Get-ChildIten` → `Get-ChildItem` |
| `unix_commands` | `ls -la`, `rm -rf`, `grep -ri`, `touch`, `which`, `export X=1`, `kill -9`, `tail -f`, `cp -r`, `ln -s`… → the native PowerShell **or** cmd equivalent, including inside pipelines |
| `powershell_param_typo` | `Get-ChildItem -Recrse` → `-Recurse` (asks PowerShell for the real parameter list) |
| `powershell_and_and` | Windows PowerShell 5.1: `a && b` → `a; if ($?) { b }` |
| `powershell_execution_policy` | `npm install` blocked by policy → `npm.cmd install`; `.\setup.ps1` → `-ExecutionPolicy Bypass -File` |
| `powershell_script_in_cwd` | `build.ps1` → `.\build.ps1` |
| `cmd_syntax_in_powershell` | `dir /s *.log` in PowerShell → `cmd /c dir /s *.log` |
| `powershell_cmdlet_in_cmd` | `Get-Process` in cmd → `powershell -NoProfile -Command "Get-Process"` |
| `cmd_forward_slash` | `dir src/app` → `dir src\app`; `./run.bat` → `.\run.bat`; `x.ps1` in cmd → `powershell -File` |
| `run_as_admin` | "Access is denied" / "requires elevation" → `gsudo …`, Windows 11 `sudo …`, or `Start-Process -Verb RunAs` |
| `sudo` | `sudo choco install git` on a machine without sudo → elevated equivalent |
| `python_launcher` | `python3 x.py` → `py -3 x.py`; `pip install` → `py -m pip install`; Microsoft Store stub |
| `git_not_command`, `git_push_upstream`, `git_pull_no_upstream`, `git_checkout_branch` | git's own hints, upstream setup, `checkout -b` / close branch names |
| `npm_unknown_command`, `winget`, `did_you_mean` | `npm isntall`, `winget isntall`, any CLI that prints "Did you mean `x`?" (cargo, …) |
| `cd_correction`, `cd_mkdir` | `cd Documnets\projcts` → `cd Documents\projects`, or create the folder and cd |

List what's active with `python -m oops --list-rules`.

## Configuration

`python -m oops --init-config` creates `%APPDATA%\oops\settings.json`:

```json
{
  "rules": ["ALL"],
  "exclude_rules": ["cd_mkdir"],
  "priority": {"python_launcher": 50},
  "require_confirmation": true,
  "rerun": true,
  "wait_command": 3,
  "wait_slow_command": 15,
  "rerun_blocklist": ["del", "remove-item", "format", "..."]
}
```

Any setting can be overridden with an environment variable, e.g. `OOPS_REQUIRE_CONFIRMATION=false`.

### Your own rules

Drop a `.py` file in `%APPDATA%\oops\rules\` (same contract as thefuck):

```python
# %APPDATA%\oops\rules\dotnet_typo.py
from oops.utils import replace_argument

shells = ["powershell", "cmd"]   # optional
priority = 900                   # optional, lower = shown first
requires_output = True           # optional

def match(command):              # command.script, .output, .shell, .script_parts, .name
    return command.name == "dotnet" and "bulid" in command.script_parts

def get_new_command(command):    # a string or a list of strings
    return replace_argument(command.script, "bulid", "build")
```

A rule that raises is skipped, never fatal. A user rule with the same name overrides a built-in one.

## How it works

**PowerShell.** The `oops` function finds the last history entry (skipping `oops` itself) and
the `ErrorRecord`s whose `InvocationInfo.HistoryId` matches it. It passes them to Python
through environment variables (avoiding 5.1's broken native-argument quoting). Python draws
the picker on stderr and writes the chosen command to a UTF-8 temp file, which the function
runs and adds to history. If no error was recorded (native programs like `git` write to stderr
rather than `$Error`), oops re-runs the command with `-EncodedCommand` and a timeout.

**cmd.exe.** A doskey macro runs Python, which reads cmd's history with
`GetConsoleCommandHistoryW`, re-runs the command via `cmd /d /s /c` to capture output, and
writes the fix to `%TEMP%\oops-fix.cmd` in the console's code page (escaping `for` variables).
The macro then `call`s that file, so `cd` and `set` take effect in your session.

## Development

```
python -m pytest -q
```

Tests use real cmd / PowerShell 5.1 / PowerShell 7 error text. `.github/workflows/ci.yml`
also runs the suite on `windows-latest`, parses the generated alias with both PowerShell
versions, and runs a real PowerShell re-run and a cmd hand-off.

## Known limitations

- A fix that assigns a variable (`$x = …`) runs inside the `oops` function, so that variable
  doesn't persist. Location changes, environment variables, and everything else do.
- cmd history comes from the console host (conhost / Windows Terminal). It isn't available
  in some embedded terminals.
- PowerShell command names are cached for 24 h in `%LOCALAPPDATA%\oops`. Delete the cache
  after installing new modules if you want them suggested right away.
