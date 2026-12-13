@echo off
rem Локальный запуск ServiceDesk: двойной клик по этому файлу.
cd /d "%~dp0"
.venv\Scripts\python manage.py migrate --noinput
start "" http://127.0.0.1:8000
.venv\Scripts\python manage.py runserver
pause
