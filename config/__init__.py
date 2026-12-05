try:
    from .celery import app as celery_app
except ImportError:  # pragma: no cover - optional during lightweight unit tests
    celery_app = None

__all__ = ("celery_app",)
