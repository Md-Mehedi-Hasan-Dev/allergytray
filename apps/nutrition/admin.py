from django.contrib import admin

from apps.nutrition.models import IngredientNutrition, MealNutrition, Nutrient, NutritionDataSource, NutritionMeasurement

admin.site.register(Nutrient)
admin.site.register(NutritionDataSource)
admin.site.register(IngredientNutrition)
admin.site.register(MealNutrition)
admin.site.register(NutritionMeasurement)
