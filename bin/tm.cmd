@echo off
rem TokenMaster CLI launcher for cmd.exe / PowerShell.
setlocal
set "TM_SCRIPT=%~dp0..\scripts\tm.py"
where python3 >nul 2>nul
if not errorlevel 1 (
  python3 "%TM_SCRIPT%" %*
  exit /b %ERRORLEVEL%
)
where py >nul 2>nul
if not errorlevel 1 (
  py -3 "%TM_SCRIPT%" %*
  exit /b %ERRORLEVEL%
)
python "%TM_SCRIPT%" %*
exit /b %ERRORLEVEL%
