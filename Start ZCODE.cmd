@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run Setup.ps1 in PowerShell first.
  pause
  exit /b 1
)
if not exist "OpenUltron\src\ultron\zcode_desktop.py" (
  echo Run Setup.ps1 to install the ZCODE overlay first.
  pause
  exit /b 1
)
if not exist "OpenUltron\src\ultron\zcode_edit.py" (
  echo Run Setup.ps1 to install the latest editing overlay.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" "OpenUltron\src\ultron\zcode_desktop.py"
if errorlevel 1 pause
