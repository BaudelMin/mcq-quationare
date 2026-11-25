@echo off
cd /d "%~dp0"
set URL=http://127.0.0.1:8000/

rem Wait (up to 30 s) for the server to accept connections, then open the default browser.
start "" /b ".venv\Scripts\python.exe" open_browser.py %URL%

echo Starting MCQ Practice at %URL%  (close this window or press Ctrl+C to stop)
".venv\Scripts\python.exe" manage.py runserver 127.0.0.1:8000
