@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
 echo Launch START_WITH_DATABASES.bat first.
 pause
 exit /b 1
)
.venv\Scripts\python.exe -u check_running.py
pause
