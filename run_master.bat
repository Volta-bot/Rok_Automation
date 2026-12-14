@echo off
setlocal
cd /d "%~dp0"

set PYTHONUTF8=1
set PYTHONUNBUFFERED=1

where pythonw >nul 2>nul
if errorlevel 1 (
    start "" python -m rok_automation.ui.master
) else (
    start "" pythonw -m rok_automation.ui.master
)
exit /b
