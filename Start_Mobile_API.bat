@echo off
cd /d "%~dp0"
"%~dp0venv\Scripts\python.exe" -m uvicorn mobile_api.server:app --host 127.0.0.1 --port 8000
pause
