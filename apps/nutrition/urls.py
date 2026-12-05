from django.urls import path

from apps.nutrition import views as v

urlpatterns = [
    path("nutrition/patients/<uuid:patient_id>/targets/", v.PatientNutritionTargetsView.as_view()),
    path("nutrition/patients/<uuid:patient_id>/daily-intake/", v.PatientDailyIntakeView.as_view()),
    path("nutrition/meals/<uuid:meal_id>/", v.MealNutritionView.as_view()),
    path("nutrients/", v.NutrientListCreateView.as_view(), name="nutrient-list"),
    path("ingredient-nutrition/", v.IngredientNutritionListCreateView.as_view(), name="ingredient-nutrition"),
    path("ingredient-nutrition/<uuid:ingredient_id>/verify/", v.IngredientNutritionVerifyView.as_view(), name="ingredient-nutrition-verify"),
]
