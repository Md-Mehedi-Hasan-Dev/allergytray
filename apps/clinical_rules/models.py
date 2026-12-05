from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel, VersionedModel


class ClinicalRule(UUIDModel, VersionedModel):
    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    category = models.CharField(max_length=64, blank=True, default="")
    is_active = models.BooleanField(default=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "clinical_rules"


class ClinicalRuleCondition(UUIDModel, TimeStampedModel):
    rule = models.ForeignKey(ClinicalRule, on_delete=models.CASCADE, related_name="conditions")
    expression = models.JSONField()
    severity = models.CharField(max_length=32, default="warning")
    message_template = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "clinical_rule_conditions"


class ClinicalRuleVersion(UUIDModel, TimeStampedModel):
    rule = models.ForeignKey(ClinicalRule, on_delete=models.CASCADE, related_name="versions")
    version_number = models.PositiveIntegerField()
    snapshot = models.JSONField(default=dict)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        db_table = "clinical_rule_versions"
        unique_together = ("rule", "version_number")


class MedicalConditionRule(UUIDModel, VersionedModel):
    condition_code = models.CharField(max_length=64, db_index=True)
    condition_name = models.CharField(max_length=255)
    expression = models.JSONField()
    severity = models.CharField(max_length=32, default="warning")
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "medical_condition_rules"


class RuleApprovalRecord(UUIDModel, TimeStampedModel):
    entity_type = models.CharField(max_length=64)
    entity_id = models.UUIDField()
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    notes = models.TextField(blank=True, default="")
    snapshot = models.JSONField(default=dict)

    class Meta:
        db_table = "rule_approval_records"
