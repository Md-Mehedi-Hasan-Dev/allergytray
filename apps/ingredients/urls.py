from django.urls import path

from apps.ingredients import views as v

urlpatterns = [
    path("ingredients/", v.IngredientListCreateView.as_view(), name="ingredient-list"),
    path("ingredients/search/", v.IngredientSearchView.as_view(), name="ingredient-search"),
    path("ingredients/normalize/", v.IngredientNormalizeView.as_view(), name="ingredient-normalize"),
    path("ingredients/<uuid:pk>/", v.IngredientDetailView.as_view(), name="ingredient-detail"),
    path("ingredients/<uuid:pk>/verify/", v.IngredientVerifyView.as_view(), name="ingredient-verify"),
    path("ingredients/<uuid:pk>/graph/", v.IngredientGraphView.as_view(), name="ingredient-graph"),
    path("ingredient-synonyms/", v.IngredientSynonymCreateView.as_view(), name="ingredient-synonym-create"),
    path("ingredient-relationships/", v.IngredientRelationshipListCreateView.as_view(), name="ingredient-relationships"),
    path("ingredient-relationships/<uuid:pk>/", v.IngredientRelationshipDetailView.as_view(), name="ingredient-relationship-detail"),
    path("ingredient-allergen-components/", v.AllergenComponentListCreateView.as_view(), name="ingredient-components"),
]
