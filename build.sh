#!/usr/bin/env bash
# Build step for Render (or any Linux host): install packages and collect static files.
set -o errexit
pip install --upgrade pip
pip install -r requirements/base.txt
python manage.py collectstatic --noinput
