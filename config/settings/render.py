"""Settings for a single-service online deployment (Render, Railway, any PaaS that gives a DATABASE_URL).

    * PostgreSQL from DATABASE_URL (falls back to SQLite if it is not set, so a quick demo still starts)
    * the verification engine runs in-process (same deterministic engine module the FastAPI service wraps), so one
      free web service is enough; set VERIFICATION_MODE=http and VERIFICATION_SERVICE_URL to use the separate FastAPI service
    * no Redis needed: Celery tasks run eagerly, cache is in memory
"""
import os
from urllib.parse import unquote, urlparse

from .base import *  # noqa: F403

DEBUG = os.getenv("DJANGO_DEBUG", "False").lower() == "true"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or SECRET_KEY  # noqa: F405

_hosts = [h.strip() for h in os.getenv("DJANGO_ALLOWED_HOSTS", "").split(",") if h.strip()]
if os.getenv("RENDER_EXTERNAL_HOSTNAME"):
    _hosts.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])
ALLOWED_HOSTS = _hosts or ["*"]
CSRF_TRUSTED_ORIGINS = [f"https://{h}" for h in _hosts if h != "*"]

_db = os.getenv("DATABASE_URL")
if _db:
    u = urlparse(_db)
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql", "NAME": u.path.lstrip("/"), "USER": unquote(u.username or ""),
        "PASSWORD": unquote(u.password or ""), "HOST": u.hostname, "PORT": str(u.port or 5432), "CONN_MAX_AGE": 60,
        "OPTIONS": {"sslmode": os.getenv("DATABASE_SSLMODE", "prefer")},
    }}
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}  # noqa: F405

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
VERIFICATION_MODE = os.getenv("VERIFICATION_MODE", "inprocess")

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
