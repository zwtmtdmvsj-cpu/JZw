@echo off
chcp 65001 >nul
cd /d "%~dp0.."

if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" scripts\start.py %*
) else (
  where py >nul 2>nul
  if not errorlevel 1 (
    py -3 scripts\start.py %*
  ) else (
    python scripts\start.py %*
  )
)
if errorlevel 1 pause
