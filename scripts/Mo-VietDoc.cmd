@echo off
setlocal
cd /d "%~dp0"
title VietDoc offline - Ctrl+C de dung
if exist "runtime\vietdoc.mv.db" (
  curl.exe --noproxy "*" -fsS --max-time 2 http://127.0.0.1:8913/health/ready 2>nul | findstr /C:"UP" >nul
  if not errorlevel 1 (
    start "" "http://127.0.0.1:8913/"
    exit /b 0
  )
)
"python\python.exe" -I -B "scripts\offline_qwen.py" "."
if errorlevel 1 (
  echo Kiem tra cac cong 8913-8915 va nhat ky trong thu muc runtime.
  pause
  exit /b 1
)
