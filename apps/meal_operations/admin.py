from django.contrib import admin

from apps.meal_operations.models import (
    IngredientSubstitutionRecord,
    MealDeliveryRecord,
    MealOrder,
    MealPreparationRecord,
)

admin.site.register(MealOrder)
admin.site.register(MealPreparationRecord)
admin.site.register(MealDeliveryRecord)
admin.site.register(IngredientSubstitutionRecord)
