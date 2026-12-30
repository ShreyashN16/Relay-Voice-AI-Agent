@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
 echo Start Relay with START_WITH_DATABASES.bat first.
 pause
 exit /b 1
)
.venv\Scripts\python.exe open_databases.py
if errorlevel 1 pause
