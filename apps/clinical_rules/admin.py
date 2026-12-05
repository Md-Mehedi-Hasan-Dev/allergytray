from django.contrib import admin

from apps.clinical_rules.models import (
    ClinicalRule,
    ClinicalRuleCondition,
    ClinicalRuleVersion,
    MedicalConditionRule,
    RuleApprovalRecord,
)

admin.site.register(ClinicalRule)
admin.site.register(ClinicalRuleCondition)
admin.site.register(ClinicalRuleVersion)
admin.site.register(MedicalConditionRule)
admin.site.register(RuleApprovalRecord)
