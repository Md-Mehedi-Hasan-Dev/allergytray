from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel


class MealConsumptionRecord(UUIDModel, TimeStampedModel):
    patient = models.ForeignKey("patients.Patient", on_delete=models.CASCADE, related_name="consumption_records")
    meal = models.ForeignKey("meals.Meal", on_delete=models.PROTECT)
    meal_version = models.ForeignKey("meals.MealVersion", on_delete=models.PROTECT)
    meal_order = models.ForeignKey(
        "meal_operations.MealOrder", on_delete=models.SET_NULL, null=True, blank=True, related_name="consumption"
    )
    planned_quantity = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    delivered_quantity = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    consumed_quantity = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    consumption_percentage = models.DecimalField(max_digits=6, decimal_places=2, default=100)
    status = models.CharField(max_length=32, default="consumed")  # consumed|partial|rejected|skipped
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    recorded_at = models.DateTimeField()
    comments = models.TextField(blank=True, default="")
    reported_symptoms = models.TextField(blank=True, default="")
    nutrition_snapshot = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "meal_consumption_records"
        ordering = ["-recorded_at"]


class PatientNutritionSummary(UUIDModel, TimeStampedModel):
    patient = models.ForeignKey("patients.Patient", on_delete=models.CASCADE, related_name="nutrition_summaries")
    summary_date = models.DateField()
    period = models.CharField(max_length=16, default="daily")
    totals = models.JSONField(default=dict)
    target_comparison = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "patient_nutrition_summaries"
        unique_together = ("patient", "summary_date", "period")


class ClinicalAlert(UUIDModel, TimeStampedModel):
    patient = models.ForeignKey("patients.Patient", on_delete=models.CASCADE, related_name="clinical_alerts")
    alert_type = models.CharField(max_length=64)
    severity = models.CharField(max_length=32, default="warning")
    message = models.TextField()
    is_acknowledged = models.BooleanField(default=False)
    acknowledged_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="acknowledged_alerts"
    )
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "clinical_alerts"
        ordering = ["-created_at"]


class AdverseReactionReport(UUIDModel, TimeStampedModel):
    patient = models.ForeignKey("patients.Patient", on_delete=models.CASCADE, related_name="adverse_reactions")
    meal = models.ForeignKey("meals.Meal", on_delete=models.SET_NULL, null=True, blank=True)
    consumption = models.ForeignKey(
        MealConsumptionRecord, on_delete=models.SET_NULL, null=True, blank=True, related_name="adverse_reports"
    )
    description = models.TextField()
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    escalated = models.BooleanField(default=True)
    escalation_notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "adverse_reaction_reports"
