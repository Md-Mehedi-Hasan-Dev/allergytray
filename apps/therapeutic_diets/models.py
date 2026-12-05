"""Configurable therapeutic diets — definitions live in PostgreSQL, not hardcoded Python."""
from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel, VersionedModel


class TherapeuticDiet(UUIDModel, VersionedModel):
    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "therapeutic_diets"
        ordering = ["code"]


class TherapeuticDietConstraint(UUIDModel, VersionedModel):
    """Constraint expression stored as typed JSON; evaluated by restricted interpreter."""

    diet = models.ForeignKey(TherapeuticDiet, on_delete=models.CASCADE, related_name="constraints")
    name = models.CharField(max_length=255)
    scope = models.CharField(max_length=32, default="per_meal")  # per_ingredient|per_meal|per_serving|daily|weekly
    severity = models.CharField(max_length=32, default="critical")  # critical|warning
    expression = models.JSONField(
        help_text="Restricted AST: {op, args} with AND/OR/NOT/comparators. Never arbitrary Python."
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "therapeutic_diet_constraints"


class PatientTherapeuticDiet(UUIDModel, TimeStampedModel):
    patient = models.ForeignKey("patients.Patient", on_delete=models.CASCADE, related_name="therapeutic_diets")
    diet = models.ForeignKey(TherapeuticDiet, on_delete=models.PROTECT, related_name="patient_assignments")
    prescribed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "patient_therapeutic_diets"
