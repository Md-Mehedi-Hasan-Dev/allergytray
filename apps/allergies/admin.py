from django.contrib import admin

from apps.allergies.models import PatientAllergy, PatientAllergyEvidence, PatientAllergyVersion

admin.site.register(PatientAllergy)
admin.site.register(PatientAllergyEvidence)
admin.site.register(PatientAllergyVersion)
