from django.urls import path

from apps.meals.views import MealAddIngredientsView, MealCreateVersionView, MealDetailView, MealListCreateView

urlpatterns = [
    path("meals/", MealListCreateView.as_view(), name="meal-list"),
    path("meals/<uuid:pk>/", MealDetailView.as_view(), name="meal-detail"),
    path("meals/<uuid:pk>/ingredients/", MealAddIngredientsView.as_view(), name="meal-ingredients"),
    path("meals/<uuid:pk>/versions/", MealCreateVersionView.as_view(), name="meal-versions"),
]
