@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
 echo Start Relay once before running these checks.
 pause
 exit /b 1
)
echo Testing configured providers with mock text and a synthetic WAV.
.venv\Scripts\python.exe check_services.py
pause
