from .base import *  # noqa: F403

DEBUG = True

CORS_ALLOW_ALL_ORIGINS = True

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Prefer Redis when available; fall back for local unit tests without Redis.
try:
    import redis  # noqa: F401
except ImportError:
    CACHES = {  # noqa: F405
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        }
    }
