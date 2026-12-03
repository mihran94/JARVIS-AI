@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Run setup.cmd first.
 exit /b 1
)
echo JARVIS live acceptance collector. Read-only: nothing is installed and nothing is started.
echo The source suite runs on this machine and may take several minutes.
echo.
".venv\Scripts\python.exe" scripts\windows_live_acceptance.py %*
set "acceptance_exit=%errorlevel%"
echo.
echo The evidence file is in this folder. Attach it to pull request 150.
if not defined CI pause
exit /b %acceptance_exit%
