"""Patient management and dietary profiles."""
from __future__ import annotations

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.accounts.models import Department
from apps.common.models import TimeStampedModel, UUIDModel, VersionedModel


class Sex(models.TextChoices):
    FEMALE = "female", "Female"
    MALE = "male", "Male"
    OTHER = "other", "Other"
    UNKNOWN = "unknown", "Unknown"


class AdmissionStatus(models.TextChoices):
    ADMITTED = "admitted", "Admitted"
    DISCHARGED = "discharged", "Discharged"
    TRANSFERRED = "transferred", "Transferred"
    OUTPATIENT = "outpatient", "Outpatient"


class AllergyDocumentationStatus(models.TextChoices):
    """Never assume empty allergy list means no allergies."""

    KNOWN_ALLERGIES = "known_allergies", "Known allergies documented"
    NO_KNOWN_ALLERGY = "no_known_allergy", "Explicitly documented NKA"
    UNKNOWN = "unknown", "Allergy status unknown"
    INCOMPLETE = "incomplete", "Incomplete allergy information"


class Patient(UUIDModel, VersionedModel):
    hospital_registration_number = models.CharField(max_length=64, unique=True, db_index=True)
    first_name = models.CharField(max_length=128)
    last_name = models.CharField(max_length=128)
    date_of_birth = models.DateField()
    sex = models.CharField(max_length=16, choices=Sex.choices, default=Sex.UNKNOWN)
    height_cm = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(Decimal("0"))]
    )
    weight_kg = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(Decimal("0"))]
    )
    bmi = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    department = models.ForeignKey(
        Department, on_delete=models.SET_NULL, null=True, blank=True, related_name="patients"
    )
    ward = models.CharField(max_length=64, blank=True, default="")
    bed_number = models.CharField(max_length=32, blank=True, default="")
    admission_status = models.CharField(
        max_length=32, choices=AdmissionStatus.choices, default=AdmissionStatus.ADMITTED
    )
    physician = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="physician_patients",
    )
    assigned_dietitian = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="dietitian_patients",
    )
    # lifecycle of the allergy profile (report Fig. 27). Only VERIFIED can clear a meal.
    allergy_profile_state = models.CharField(max_length=20, default="DRAFT", db_index=True)
    allergy_profile_submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    allergy_documentation_status = models.CharField(
        max_length=32,
        choices=AllergyDocumentationStatus.choices,
        default=AllergyDocumentationStatus.UNKNOWN,
    )
    medical_history_summary = models.TextField(blank=True, default="")
    feeding_swallowing_restrictions = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "patients"
        ordering = ["last_name", "first_name"]

    def __str__(self) -> str:
        return f"{self.hospital_registration_number} — {self.last_name}, {self.first_name}"

    def recalculate_bmi(self) -> None:
        if self.height_cm and self.weight_kg and self.height_cm > 0:
            height_m = Decimal(self.height_cm) / Decimal("100")
            self.bmi = (Decimal(self.weight_kg) / (height_m * height_m)).quantize(Decimal("0.01"))
        else:
            self.bmi = None

    def save(self, *args, **kwargs):
        self.recalculate_bmi()
        super().save(*args, **kwargs)


class PatientAdmission(UUIDModel, TimeStampedModel):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="admissions")
    admitted_at = models.DateTimeField()
    discharged_at = models.DateTimeField(null=True, blank=True)
    ward = models.CharField(max_length=64, blank=True, default="")
    bed_number = models.CharField(max_length=32, blank=True, default="")
    department = models.ForeignKey(
        Department, on_delete=models.SET_NULL, null=True, blank=True, related_name="admissions"
    )
    admitting_physician = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    reason = models.TextField(blank=True, default="")
    status = models.CharField(max_length=32, choices=AdmissionStatus.choices, default=AdmissionStatus.ADMITTED)

    class Meta:
        db_table = "patient_admissions"
        ordering = ["-admitted_at"]


class PatientMedicalCondition(UUIDModel, TimeStampedModel):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="medical_conditions")
    condition_code = models.CharField(max_length=64, blank=True, default="")
    condition_name = models.CharField(max_length=255)
    icd_code = models.CharField(max_length=32, blank=True, default="")
    severity = models.CharField(max_length=64, blank=True, default="")
    diagnosed_on = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True, default="")
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        db_table = "patient_medical_conditions"
        ordering = ["condition_name"]


class PatientMedicalHistory(UUIDModel, TimeStampedModel):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="medical_history_entries")
    title = models.CharField(max_length=255)
    description = models.TextField()
    recorded_on = models.DateField(null=True, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        db_table = "patient_medical_history"
        ordering = ["-created_at"]
        verbose_name_plural = "patient medical history"


class PatientDietaryRestriction(UUIDModel, TimeStampedModel):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="dietary_restrictions")
    restriction_type = models.CharField(max_length=64)  # ingredient|nutrient|meal|texture|fluid|portion
    target_key = models.CharField(max_length=128)  # ingredient id/name key / nutrient code / etc.
    operator = models.CharField(max_length=32, default="prohibit")
    value = models.JSONField(default=dict, blank=True)
    is_critical = models.BooleanField(default=False)
    prescribed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "patient_dietary_restrictions"


class PatientNutritionTarget(UUIDModel, TimeStampedModel):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="nutrition_targets")
    nutrient_code = models.CharField(max_length=64)
    min_value = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    max_value = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    target_value = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    unit = models.CharField(max_length=32)
    period = models.CharField(max_length=32, default="daily")  # daily|per_meal|weekly
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "patient_nutrition_targets"
        unique_together = ("patient", "nutrient_code", "period")


class PatientPreference(UUIDModel, TimeStampedModel):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="preferences")
    preference_type = models.CharField(max_length=64)  # like|dislike|religious|cultural|texture
    key = models.CharField(max_length=128)
    value = models.JSONField(default=dict, blank=True)
    weight = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("1.0"))
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "patient_preferences"
