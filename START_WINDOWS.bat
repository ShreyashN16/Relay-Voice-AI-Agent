@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -3.12 -m venv .venv
if not exist .venv\Scripts\python.exe goto failed
if not exist .venv\relay4.ready (
 .venv\Scripts\python.exe -m pip install -r requirements.txt || goto failed
 echo installed > .venv\relay4.ready
)
if /i "%1"=="keys" (
 .venv\Scripts\python.exe setup_keys.py
 pause
 exit /b
)
if /i "%~1"=="--databases" (
 .venv\Scripts\python.exe -u launch.py --databases
) else (
 .venv\Scripts\python.exe -u launch.py
)
if errorlevel 1 goto failed
exit /b 0
:failed
echo Startup stopped. Read the error above. For native database setup see NATIVE_DATABASES.md.
pause
exit /b 1
