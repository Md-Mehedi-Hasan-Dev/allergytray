# Deployment Guide

## Components

- `web` — Django/DRF
- `verification` — FastAPI engine
- `db` — PostgreSQL 16
- `redis` — broker/cache
- `celery` — async workers
- `nginx` — reverse proxy (optional)

## Steps

1. Copy `.env.example` → `.env` and set strong secrets.
2. `docker compose up --build -d`
3. `docker compose exec web python manage.py migrate`
4. `docker compose exec web python manage.py seed_roles`
5. `docker compose exec web python manage.py createsuperuser`
6. Assign roles via admin or UserRole API/admin.
7. Configure hospital clinical rules and therapeutic diets in DB (not code).
8. Enable TLS at the reverse proxy; set `SESSION_COOKIE_SECURE` / CSRF secure in production settings.
9. Schedule PostgreSQL backups (`pg_dump`) and Redis persistence as required by hospital policy.

## Health checks

- Django: `GET /health/`
- FastAPI: `GET /health`

## No ML infrastructure

Do not deploy model servers, feature stores, or training workers.
