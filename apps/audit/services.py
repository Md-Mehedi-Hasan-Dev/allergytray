from __future__ import annotations

from typing import Any

from apps.audit.models import AuditLog


def write_audit(
    *,
    action: str,
    entity_type: str,
    entity_id: Any = "",
    actor=None,
    request=None,
    success: bool = True,
    details: dict | None = None,
) -> AuditLog:
    ip = None
    path = ""
    method = ""
    if request is not None:
        path = getattr(request, "path", "") or ""
        method = getattr(request, "method", "") or ""
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
        if forwarded:
            ip = forwarded.split(",")[0].strip()
        else:
            ip = request.META.get("REMOTE_ADDR")
        if actor is None and getattr(request, "user", None) and request.user.is_authenticated:
            actor = request.user
    return AuditLog.objects.create(
        actor=actor,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else "",
        request_path=path,
        request_method=method,
        ip_address=ip,
        success=success,
        details=details or {},
    )
