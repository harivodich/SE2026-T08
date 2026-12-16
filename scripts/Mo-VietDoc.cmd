@echo off
setlocal
cd /d "%~dp0"
title VietDoc offline - Ctrl+C de dung
"python\python.exe" -I -B "scripts\offline_qwen.py" "."
if errorlevel 1 (
  echo Kiem tra cac cong 8913-8915 va nhat ky trong thu muc runtime.
  pause
  exit /b 1
)
