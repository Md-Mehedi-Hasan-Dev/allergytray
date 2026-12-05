from django.contrib import admin

from apps.therapeutic_diets.models import PatientTherapeuticDiet, TherapeuticDiet, TherapeuticDietConstraint

admin.site.register(TherapeuticDiet)
admin.site.register(TherapeuticDietConstraint)
admin.site.register(PatientTherapeuticDiet)
