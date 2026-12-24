@echo off
chcp 65001 >nul
cd /d "%~dp0.."

set "PY="
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not defined PY (
  py -3 --version >nul 2>nul
  if not errorlevel 1 set "PY=py -3"
)
if not defined PY (
  python --version >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo [start] 未找到 Python，请先安装 Python 3.12+ 并勾选 "Add python.exe to PATH"，然后重新双击本脚本。
  echo [start] 下载地址：https://www.python.org/downloads/
  pause
  exit /b 1
)
%PY% scripts\start.py %*
if errorlevel 1 pause
