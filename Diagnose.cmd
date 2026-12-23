@echo off
rem Diagnosis: read-only checks, the result is copied to the clipboard
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0_kit\kit\diagnose.ps1"
echo.
pause
