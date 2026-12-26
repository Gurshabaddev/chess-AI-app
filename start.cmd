@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\ready" goto setup
".venv\Scripts\python.exe" setup_app.py --refresh
if errorlevel 1 exit /b 1
goto run
:setup
py -3.12 setup_app.py
if errorlevel 1 exit /b 1
:run
".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8765 --ws websockets-sansio --ws-max-size 4096
