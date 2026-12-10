# Writes tests/data/ps51_commands.tsv: the commands a stock Windows machine has,
# as "<Kind>`t<Name>" lines (Kind = Alias, Function, Cmdlet or Application);
# alias lines add "`t<Definition>", the command the alias runs.
# Only in-box modules and programs in Windows and System32 are kept, so the snapshot doesn't
# depend on (or leak) what else is installed on the machine that runs it.
# Run with Windows PowerShell 5.1:  powershell -NoProfile -File scripts\snapshot_commands.ps1
$ErrorActionPreference = 'Stop'
$roots = @($PSHOME, "$env:windir\System32\WindowsPowerShell\v1.0\Modules") | ForEach-Object { $_.ToLower() }
$inbox = @{}
foreach ($m in Get-Module -ListAvailable) {
    $base = "$($m.ModuleBase)".ToLower()
    if ($roots | Where-Object { $base.StartsWith($_) }) { $inbox[$m.Name] = $true }
}
# Get-Help, Where-Object, ForEach-Object... come from a snap-in, not a module.
$inbox['Microsoft.PowerShell.Core'] = $true
# Commands with no module (core aliases such as gi, ls, cd) are in-box too.
# Filtering by module name works for aliases whose module isn't loaded yet.
function Test-Inbox($cmd) { -not $cmd.ModuleName -or $inbox.ContainsKey($cmd.ModuleName) }
$rows = Get-Command -CommandType Alias, Function, Cmdlet -ErrorAction SilentlyContinue |
    Where-Object { Test-Inbox $_ } |
    ForEach-Object { "$($_.CommandType)`t$($_.Name)" + $(if ($_.CommandType -eq "Alias") { "`t$($_.Definition)" }) }
$exts = '.exe', '.com', '.bat', '.cmd'
$rows += Get-ChildItem "$env:windir\System32", "$env:windir" -File |
    Where-Object { $exts -contains $_.Extension.ToLower() } |
    ForEach-Object { "Application`t$($_.BaseName)" }
$out = Join-Path $PSScriptRoot '..\tests\data\ps51_commands.tsv'
$rows | Sort-Object -Unique | Set-Content -Encoding UTF8 $out
"wrote $(@($rows).Count) rows to $out"
