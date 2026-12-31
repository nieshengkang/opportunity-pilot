@echo off
setlocal
powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "%~dp0Manage-CanvasSync.ps1" -Action start %*
if errorlevel 1 (
    if "%~1"=="" pause
    exit /b 1
)
exit /b 0
