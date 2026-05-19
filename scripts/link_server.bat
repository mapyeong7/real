@echo off
setlocal

set "SCRIPT_DIR=%~dp0"
set "LOG_FILE=%SCRIPT_DIR%..\output\link_server.log"

echo Starting auction link server on http://127.0.0.1:8765
echo Log: %LOG_FILE%
echo.

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%link_server.ps1" 1>>"%LOG_FILE%" 2>>&1

if errorlevel 1 (
    echo.
    echo Link server stopped with an error.
    pause
)
