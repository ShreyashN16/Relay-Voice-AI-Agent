@echo off
cd /d "%~dp0"
if not exist "live" mkdir live
start "" explorer.exe "%CD%\live"
