@echo off
setlocal
if not exist "%~dp0..\frontend\public\demo-backup.webm" (
  echo Missing video: frontend\public\demo-backup.webm
  exit /b 1
)
start "" "%~dp0..\docs\demo\backup.html"
