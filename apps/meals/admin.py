from django.contrib import admin

from apps.meals.models import (
    CrossContactDeclaration,
    FoodSupplier,
    Meal,
    MealPreparationMethod,
    MealVersion,
    Recipe,
    RecipeIngredient,
)

admin.site.register(Meal)
admin.site.register(MealVersion)
admin.site.register(Recipe)
admin.site.register(RecipeIngredient)
admin.site.register(MealPreparationMethod)
admin.site.register(CrossContactDeclaration)
admin.site.register(FoodSupplier)
