from django.contrib import admin

from apps.verification.models import (
    VerificationFinding,
    VerificationRequest,
    VerificationRuleTrace,
    VerificationRun,
    VerificationStageResult,
)

admin.site.register(VerificationRequest)
admin.site.register(VerificationRun)
admin.site.register(VerificationStageResult)
admin.site.register(VerificationFinding)
admin.site.register(VerificationRuleTrace)
