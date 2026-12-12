@echo off
setlocal
cd /d "%~dp0"
where py.exe >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    py -3 app.py --open
) else (
    python app.py --open
)
if errorlevel 1 pause
