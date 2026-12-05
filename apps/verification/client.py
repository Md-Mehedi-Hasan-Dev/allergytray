"""Bridge from Django to the verification engine. Two interchangeable modes (settings.VERIFICATION_MODE):
  inprocess  the engine is imported and called directly: no second server to start (default for local runs).
  http       the independently deployable FastAPI service is called (docker / production).
Both run exactly the same deterministic code, so results are identical."""
from __future__ import annotations

from typing import Any, Dict

from django.conf import settings


class VerificationServiceError(Exception):
    pass


def call_verification_service(payload: Dict[str, Any]) -> Dict[str, Any]:
    if getattr(settings, "VERIFICATION_MODE", "http") == "inprocess":
        return _run_inprocess(payload)
    return _run_http(payload)


def _run_inprocess(payload: Dict[str, Any]) -> Dict[str, Any]:
    from verification_service.engine.orchestrator import VerificationOrchestrator
    from verification_service.schemas.verification import VerificationCheckRequest
    try:
        request = VerificationCheckRequest.model_validate(payload)
    except Exception as exc:  # a malformed payload is a technical failure, never a verdict
        raise VerificationServiceError(f"Invalid verification payload: {exc}") from exc
    return VerificationOrchestrator().run(request).model_dump(mode="json")


def _run_http(payload: Dict[str, Any]) -> Dict[str, Any]:
    import httpx
    url = settings.VERIFICATION_SERVICE_URL.rstrip("/") + "/v1/verify"
    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.post(url, json=payload, headers={"X-Internal-Token": settings.INTERNAL_API_TOKEN})
    except httpx.HTTPError as exc:
        raise VerificationServiceError(str(exc)) from exc
    if response.status_code >= 400:
        raise VerificationServiceError(f"Verification service error: {response.status_code} {response.text}")
    return response.json()
