from django.urls import path

from apps.meal_operations.views import IngredientSubstitutionView, MealOrderListCreateView, MealOrderTransitionView, OrdersFromPlanView

urlpatterns = [
    path("meal-orders/", MealOrderListCreateView.as_view()),
    path("meal-orders/from-plan/", OrdersFromPlanView.as_view()),
    path("meal-orders/<uuid:pk>/transition/", MealOrderTransitionView.as_view()),
    path("meal-orders/<uuid:pk>/substitutions/", IngredientSubstitutionView.as_view()),
]
