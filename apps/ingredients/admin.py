from django.contrib import admin

from apps.ingredients.models import (
    Ingredient,
    IngredientAllergenComponent,
    IngredientComposition,
    IngredientRelationship,
    IngredientSource,
    IngredientSynonym,
    IngredientVerificationRecord,
)

admin.site.register(Ingredient)
admin.site.register(IngredientSynonym)
admin.site.register(IngredientRelationship)
admin.site.register(IngredientComposition)
admin.site.register(IngredientAllergenComponent)
admin.site.register(IngredientSource)
admin.site.register(IngredientVerificationRecord)
