from django.contrib import admin

from apps.tracking.models import AdverseReactionReport, ClinicalAlert, MealConsumptionRecord, PatientNutritionSummary

admin.site.register(MealConsumptionRecord)
admin.site.register(PatientNutritionSummary)
admin.site.register(ClinicalAlert)
admin.site.register(AdverseReactionReport)
