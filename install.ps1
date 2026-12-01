# TokenMaster AI installer (Windows 10/11, PowerShell 5.1+).
# Usage: .\install.ps1 [--scope user|project|local] [--statusline] [--dry-run] [--update] [--repair] [--reinstall] [--yes]
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Probe = "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)"
$Py = $null
$PyArgs = @()
foreach ($c in @("py", "python3", "python")) {
    $cmd = Get-Command $c -ErrorAction SilentlyContinue
    if (-not $cmd) { continue }
    $pre = @()
    if ($c -eq "py") { $pre = @("-3") }
    try { & $cmd.Source @pre -c $Probe 2>$null } catch { continue }
    if ($LASTEXITCODE -eq 0) { $Py = $cmd.Source; $PyArgs = $pre; break }
}
if (-not $Py) { Write-Host "TokenMaster AI needs Python 3.9 or newer on PATH." -ForegroundColor Red; exit 1 }
& $Py @PyArgs (Join-Path $Root "scripts\installer.py") @args
exit $LASTEXITCODE
