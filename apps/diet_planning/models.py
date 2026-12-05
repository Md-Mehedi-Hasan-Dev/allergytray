from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel, VersionedModel


class DietPlanState(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    GENERATING = "GENERATING", "Generating"
    GENERATED = "GENERATED", "Generated"
    DIETITIAN_REVIEW = "DIETITIAN_REVIEW", "Dietitian review"
    SUBMITTED_FOR_DOCTOR = "SUBMITTED_FOR_DOCTOR", "Submitted for doctor"
    DOCTOR_REVIEW = "DOCTOR_REVIEW", "Doctor review"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    MODIFICATION_REQUIRED = "MODIFICATION_REQUIRED", "Modification required"
    ACTIVE = "ACTIVE", "Active"
    SUSPENDED = "SUSPENDED", "Suspended"
    EXPIRED = "EXPIRED", "Expired"
    REVOKED = "REVOKED", "Revoked"


class DietPlan(UUIDModel, VersionedModel):
    patient = models.ForeignKey("patients.Patient", on_delete=models.CASCADE, related_name="diet_plans")
    title = models.CharField(max_length=255)
    plan_type = models.CharField(max_length=32, default="daily")  # daily|weekly
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=32, choices=DietPlanState.choices, default=DietPlanState.DRAFT)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="created_diet_plans"
    )
    dietitian_notes = models.TextField(blank=True, default="")
    current_version_number = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "diet_plans"
        ordering = ["-created_at"]


class DietPlanVersion(UUIDModel, VersionedModel):
    diet_plan = models.ForeignKey(DietPlan, on_delete=models.CASCADE, related_name="versions")
    version_number = models.PositiveIntegerField()
    snapshot = models.JSONField(default=dict, blank=True)
    nutrition_totals = models.JSONField(default=dict, blank=True)
    # fingerprint of the patient's clinical profile when this version was verified; a mismatch means "stale"
    profile_fingerprint = models.CharField(max_length=64, blank=True, default="")
    is_current = models.BooleanField(default=True)

    class Meta:
        db_table = "diet_plan_versions"
        unique_together = ("diet_plan", "version_number")


class DietPlanMeal(UUIDModel, TimeStampedModel):
    diet_plan_version = models.ForeignKey(DietPlanVersion, on_delete=models.CASCADE, related_name="meals")
    meal = models.ForeignKey("meals.Meal", on_delete=models.PROTECT)
    meal_version = models.ForeignKey("meals.MealVersion", on_delete=models.PROTECT)
    service_date = models.DateField()
    meal_category = models.CharField(max_length=32)
    portion_multiplier = models.DecimalField(max_digits=6, decimal_places=3, default=1)
    verification_classification = models.CharField(max_length=16, blank=True, default="")
    verification_run = models.ForeignKey(
        "verification.VerificationRun", on_delete=models.SET_NULL, null=True, blank=True
    )
    notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "diet_plan_meals"
        ordering = ["service_date", "meal_category"]


class DietPlanApproval(UUIDModel, TimeStampedModel):
    diet_plan = models.ForeignKey(DietPlan, on_delete=models.CASCADE, related_name="approvals")
    decision = models.CharField(max_length=32)  # approved|rejected|modification_required
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    notes = models.TextField(blank=True, default="")
    patient_profile_version = models.PositiveIntegerField(default=1)
    plan_version_number = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "diet_plan_approvals"
        ordering = ["-created_at"]


class DietPlanRevision(UUIDModel, TimeStampedModel):
    diet_plan = models.ForeignKey(DietPlan, on_delete=models.CASCADE, related_name="revisions")
    summary = models.TextField()
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "diet_plan_revisions"
