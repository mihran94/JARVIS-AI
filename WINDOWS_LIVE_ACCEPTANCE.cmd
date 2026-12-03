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
echo.
echo The evidence file is in this folder. Attach it to pull request 150.
pause
