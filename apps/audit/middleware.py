class AuditRequestMiddleware:
    """Attach request id / marker; detailed audits are written explicitly in services."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.audit_enabled = True
        return self.get_response(request)
