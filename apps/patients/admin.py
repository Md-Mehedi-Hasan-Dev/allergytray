from django.contrib import admin

from apps.patients.models import (
    Patient,
    PatientAdmission,
    PatientDietaryRestriction,
    PatientMedicalCondition,
    PatientMedicalHistory,
    PatientNutritionTarget,
    PatientPreference,
)

admin.site.register(Patient)
admin.site.register(PatientAdmission)
admin.site.register(PatientMedicalCondition)
admin.site.register(PatientMedicalHistory)
admin.site.register(PatientDietaryRestriction)
admin.site.register(PatientNutritionTarget)
admin.site.register(PatientPreference)
