@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_prod.ps1" %*
endlocal
