"""Local run settings: zero external services.

    SQLite database, in-memory cache, eager Celery, verification engine called in-process.
    Set USE_POSTGRES=1 (and the POSTGRES_* variables) to use PostgreSQL instead.
"""
import os

from .base import *  # noqa: F403

DEBUG = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "local-dev-only-secret-key-do-not-use-in-production")

if os.getenv("USE_POSTGRES") != "1":
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}  # noqa: F405

# plain static files: no collectstatic step needed while developing
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
CORS_ALLOW_ALL_ORIGINS = True
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
VERIFICATION_MODE = os.getenv("VERIFICATION_MODE", "inprocess")
INTERNAL_API_TOKEN = "local-internal-token"
HOSPITAL_NAME = os.getenv("HOSPITAL_NAME", "Demo General Hospital")
