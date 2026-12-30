@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
 echo Run START_WITH_DATABASES.bat once first.
 pause
 exit /b 1
)
echo Installing the optional Whisper engine and multilingual model, about 148 MB plus packages.
.venv\Scripts\python.exe -m pip install --only-binary=:all: pywhispercpp==1.5.3 || goto failed
.venv\Scripts\python.exe -u install_speech.py || goto failed
pause
exit /b 0
:failed
echo Optional installation failed. Vosk remains available.
pause
exit /b 1
