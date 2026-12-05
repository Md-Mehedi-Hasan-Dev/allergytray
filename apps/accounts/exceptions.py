"""Consistent API error shape and domain-error mapping.
Every error becomes {"success": false, "error": {"code", "message", "details"}} with a meaningful status:
invalid state transition -> 409, not allowed to transition -> 403, bad input -> 400, verification engine unreachable -> 502.
Unexpected errors never leak internals unless DEBUG."""
import logging

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


class DomainError(Exception):
    """A rule of the domain was broken (bad request from the user's point of view)."""
    status_code = status.HTTP_400_BAD_REQUEST
    code = "domain_error"

    def __init__(self, message: str, *, code: str = "", status_code: int = 0, details=None):
        super().__init__(message)
        self.message = message
        self.code = code or self.code
        self.status_code = status_code or self.status_code
        self.details = details


def _error(code, message, http_status, details=None):
    return Response({"success": False, "error": {"code": code, "message": message, "details": details if details is not None else message}}, status=http_status)


def api_exception_handler(exc, context):
    from apps.common.state_machine import InvalidTransitionError, UnauthorizedTransitionError
    from apps.verification.client import VerificationServiceError

    if isinstance(exc, DomainError):
        return _error(exc.code, exc.message, exc.status_code, exc.details)
    if isinstance(exc, InvalidTransitionError):
        return _error("invalid_transition", str(exc), status.HTTP_409_CONFLICT)
    if isinstance(exc, UnauthorizedTransitionError):
        return _error("transition_not_permitted", str(exc), status.HTTP_403_FORBIDDEN)
    if isinstance(exc, VerificationServiceError):
        return _error("verification_unavailable", "The verification engine could not be reached. Nothing was approved.", status.HTTP_502_BAD_GATEWAY, str(exc))
    if isinstance(exc, DjangoValidationError):
        return _error("validation_error", "; ".join(exc.messages), status.HTTP_400_BAD_REQUEST, exc.message_dict if hasattr(exc, "error_dict") else exc.messages)
    response = exception_handler(exc, context)
    if response is None:
        logger.exception("Unhandled API error", exc_info=exc)
        return _error("server_error", f"{type(exc).__name__}: {exc}" if settings.DEBUG else "Unexpected server error", status.HTTP_500_INTERNAL_SERVER_ERROR)
    response.data = {"success": False, "error": {"code": getattr(exc, "default_code", "error"), "message": _extract_message(response.data), "details": response.data}}
    return response


def _extract_message(data) -> str:
    if isinstance(data, dict):
        if "detail" in data:
            return str(data["detail"])
        for key, value in data.items():
            inner = _extract_message(value)
            return f"{key}: {inner}" if key not in {"non_field_errors"} else inner
    if isinstance(data, list) and data:
        return _extract_message(data[0])
    return str(data)


def success_response(data=None, message: str = "ok", status_code: int = 200) -> Response:
    return Response({"success": True, "message": message, "data": data}, status=status_code)
