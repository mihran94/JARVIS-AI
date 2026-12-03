@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo FAIL: Approved Python environment not found.
  exit /b 1
)
set QT_QPA_PLATFORM=offscreen
.venv\Scripts\python.exe -m pytest -q %*
set "TEST_EXIT=%errorlevel%"
if not defined CI pause
exit /b %TEST_EXIT%
