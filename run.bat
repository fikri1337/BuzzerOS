@echo off
cd /d "%~dp0"
echo Starting Empas Guard API on http://127.0.0.1:8000
start "" "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" main.py
echo.
echo Dashboard dev server: cd frontend ^&^& npm run dev
echo Production build: cd frontend ^&^& npm run build
pause
