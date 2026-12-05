@echo off
REM Start AllergyTray locally with SQLite and demo data.
cd /d "%~dp0"
if not exist .venv python -m venv .venv
call .venv\Scripts\activate.bat
pip install -q -r requirements\base.txt
set DJANGO_SETTINGS_MODULE=config.settings.local
python manage.py migrate --noinput
python manage.py seed_demo
echo Open http://127.0.0.1:8000  (physician@demo.hospital / Demo@12345)
python manage.py runserver
pause
