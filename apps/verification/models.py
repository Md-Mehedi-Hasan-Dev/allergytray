from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel, VersionedModel


class SafetyClassification(models.TextChoices):
    SAFE = "SAFE", "Safe"
    WARNING = "WARNING", "Warning"
    UNSAFE = "UNSAFE", "Unsafe"
    FAILED = "FAILED", "Failed"


class VerificationRunState(models.TextChoices):
    PENDING = "PENDING", "Pending"
    PROFILE_LOADING = "PROFILE_LOADING", "Profile loading"
    INGREDIENT_VALIDATION = "INGREDIENT_VALIDATION", "Ingredient validation"
    ALLERGY_CHECK = "ALLERGY_CHECK", "Allergy check"
    MEDICAL_RULE_CHECK = "MEDICAL_RULE_CHECK", "Medical rule check"
    THERAPEUTIC_DIET_CHECK = "THERAPEUTIC_DIET_CHECK", "Therapeutic diet check"
    NUTRITION_CHECK = "NUTRITION_CHECK", "Nutrition check"
    RESULT_GENERATION = "RESULT_GENERATION", "Result generation"
    COMPLETED = "COMPLETED", "Completed"
    FAILED = "FAILED", "Failed"
    REQUIRES_REVIEW = "REQUIRES_REVIEW", "Requires review"
    SUPERSEDED = "SUPERSEDED", "Superseded"


class VerificationRequest(UUIDModel, TimeStampedModel):
    patient = models.ForeignKey("patients.Patient", on_delete=models.CASCADE, related_name="verification_requests")
    meal = models.ForeignKey("meals.Meal", on_delete=models.CASCADE, related_name="verification_requests")
    meal_version = models.ForeignKey(
        "meals.MealVersion", on_delete=models.CASCADE, related_name="verification_requests"
    )
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    purpose = models.CharField(max_length=64, default="meal_safety")
    status = models.CharField(max_length=32, default="pending")

    class Meta:
        db_table = "verification_requests"
        ordering = ["-created_at"]


class VerificationRun(UUIDModel, VersionedModel):
    request = models.ForeignKey(VerificationRequest, on_delete=models.CASCADE, related_name="runs")
    status = models.CharField(max_length=32, choices=VerificationRunState.choices, default=VerificationRunState.PENDING)
    classification = models.CharField(
        max_length=16, choices=SafetyClassification.choices, null=True, blank=True
    )
    explanation = models.TextField(blank=True, default="")
    report = models.JSONField(default=dict, blank=True)
    headline = models.CharField(max_length=500, blank=True, default="")
    # sha256 of the exact engine input + engine version: lets a verdict be reproduced and detected as stale
    input_hash = models.CharField(max_length=64, blank=True, default="", db_index=True)
    engine_version = models.CharField(max_length=32, blank=True, default="")
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    error_message = models.TextField(blank=True, default="")

    class Meta:
        db_table = "verification_runs"
        ordering = ["-created_at"]


class VerificationStageResult(UUIDModel, TimeStampedModel):
    run = models.ForeignKey(VerificationRun, on_delete=models.CASCADE, related_name="stage_results")
    stage = models.CharField(max_length=64)
    status = models.CharField(max_length=32, default="ok")
    details = models.JSONField(default=dict, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "verification_stage_results"
        ordering = ["created_at"]


class VerificationFinding(UUIDModel, TimeStampedModel):
    run = models.ForeignKey(VerificationRun, on_delete=models.CASCADE, related_name="findings")
    patient_id = models.UUIDField()
    meal_id = models.UUIDField()
    ingredient_id = models.UUIDField(null=True, blank=True)
    allergy_id = models.UUIDField(null=True, blank=True)
    conflict_category = models.CharField(max_length=64)
    severity = models.CharField(max_length=32)
    matching_method = models.CharField(max_length=64, blank=True, default="")
    evidence_source = models.CharField(max_length=255, blank=True, default="")
    rule_id = models.CharField(max_length=64, blank=True, default="")
    explanation = models.TextField()
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "verification_findings"
        ordering = ["created_at"]


class VerificationRuleTrace(UUIDModel, TimeStampedModel):
    run = models.ForeignKey(VerificationRun, on_delete=models.CASCADE, related_name="rule_traces")
    rule_id = models.CharField(max_length=64)
    rule_name = models.CharField(max_length=255, blank=True, default="")
    passed = models.BooleanField(null=True, blank=True)   # null = not evaluated / no rule attached
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "verification_rule_traces"
