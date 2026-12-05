#!/usr/bin/env bash
# Start AllergyTray locally with SQLite and demo data.
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -q -r requirements/base.txt
export DJANGO_SETTINGS_MODULE=config.settings.local
python manage.py migrate --noinput
python manage.py seed_demo
echo "Open http://127.0.0.1:8000  (physician@demo.hospital / Demo@12345)"
python manage.py runserver
