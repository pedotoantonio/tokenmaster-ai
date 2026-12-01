# TokenMaster AI uninstaller (Windows 10/11, PowerShell 5.1+).
# Usage: .\uninstall.ps1 [--scope user|project|local] [--purge-data --yes] [--dry-run] [--rollback]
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
$Installer = Join-Path $Root "scripts\installer.py"
if ($args -contains "--rollback") { & $Py @PyArgs $Installer @args }
else { & $Py @PyArgs $Installer --uninstall @args }
exit $LASTEXITCODE
