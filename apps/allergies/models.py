"""Patient allergy records and profile versioning."""
from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel, VersionedModel
from apps.patients.models import Patient


class AllergySeverity(models.TextChoices):
    MILD = "mild", "Mild"
    MODERATE = "moderate", "Moderate"
    SEVERE = "severe", "Severe"
    CRITICAL = "critical", "Critical / Anaphylaxis risk"
    UNKNOWN = "unknown", "Unknown"


class AllergyVerificationStatus(models.TextChoices):
    SUSPECTED = "suspected", "Suspected"
    CONFIRMED = "confirmed", "Confirmed"
    UNVERIFIED = "unverified", "Unverified"
    RULED_OUT = "ruled_out", "Ruled out"
    INACTIVE = "inactive", "Inactive"


class AllergyProfileState(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    SUBMITTED = "SUBMITTED", "Submitted"
    UNDER_REVIEW = "UNDER_REVIEW", "Under review"
    VERIFIED = "VERIFIED", "Verified"
    REJECTED = "REJECTED", "Rejected"
    NEEDS_UPDATE = "NEEDS_UPDATE", "Needs update"
    SUPERSEDED = "SUPERSEDED", "Superseded"


class PatientAllergy(UUIDModel, VersionedModel):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="allergies")
    ingredient = models.ForeignKey(
        "ingredients.Ingredient",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="patient_allergies",
    )
    original_recorded_name = models.CharField(max_length=255)
    normalized_identity = models.CharField(max_length=255, blank=True, default="")
    severity = models.CharField(max_length=32, choices=AllergySeverity.choices, default=AllergySeverity.UNKNOWN)
    reaction_description = models.TextField(blank=True, default="")
    clinical_history = models.TextField(blank=True, default="")
    verification_status = models.CharField(
        max_length=32,
        choices=AllergyVerificationStatus.choices,
        default=AllergyVerificationStatus.UNVERIFIED,
    )
    recorded_date = models.DateField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="verified_allergies",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    clinical_notes = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "patient_allergies"
        indexes = [
            models.Index(fields=["patient", "is_active"]),
            models.Index(fields=["verification_status"]),
        ]

    def __str__(self) -> str:
        return f"{self.patient_id}:{self.original_recorded_name}:{self.verification_status}"


class PatientAllergyEvidence(UUIDModel, TimeStampedModel):
    allergy = models.ForeignKey(PatientAllergy, on_delete=models.CASCADE, related_name="evidence")
    evidence_type = models.CharField(max_length=64)
    summary = models.TextField()
    source = models.CharField(max_length=255, blank=True, default="")
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        db_table = "patient_allergy_evidence"


class PatientAllergyVersion(UUIDModel, TimeStampedModel):
    """Snapshot of allergy profile state machine versions."""

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="allergy_versions")
    version_number = models.PositiveIntegerField()
    status = models.CharField(max_length=32, choices=AllergyProfileState.choices, default=AllergyProfileState.DRAFT)
    snapshot = models.JSONField(default=dict)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="submitted_allergy_versions",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_allergy_versions",
    )
    review_notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "patient_allergy_versions"
        unique_together = ("patient", "version_number")
        ordering = ["-version_number"]
