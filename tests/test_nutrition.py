from decimal import Decimal

import pytest

from apps.ingredients.models import Ingredient
from apps.ingredients.normalization import normalize_ingredient_text
from apps.nutrition.calculations import calculate_meal_nutrition, contribution_for_ingredient
from apps.nutrition.models import IngredientNutrition, Nutrient


@pytest.mark.django_db
def test_nutrition_contribution_formula():
    ing = Ingredient.objects.create(
        canonical_name="Oats",
        normalized_name=normalize_ingredient_text("Oats"),
        verification_status="verified",
    )
    nutrient = Nutrient.objects.create(code="energy_kcal", name="Energy", unit="kcal")
    IngredientNutrition.objects.create(
        ingredient=ing,
        nutrient=nutrient,
        nutrient_value=Decimal("389"),
        reference_quantity=Decimal("100"),
        reference_unit="g",
        verification_status="verified",
    )
    rows = contribution_for_ingredient(ingredient_id=ing.id, quantity=Decimal("50"), unit="g")
    assert len(rows) == 1
    assert float(rows[0]["value"]) == pytest.approx(194.5)


@pytest.mark.django_db
def test_missing_nutrition_not_zero():
    ing = Ingredient.objects.create(
        canonical_name="Mystery",
        normalized_name=normalize_ingredient_text("Mystery"),
    )

    class RI:
        ingredient_id = ing.id
        quantity = Decimal("10")
        unit = "g"
        ingredient = ing

    result = calculate_meal_nutrition([RI()])
    assert result["overall_status"] in {"INCOMPLETE", "UNKNOWN"}  # all values missing -> UNKNOWN (never zero)
    assert "Mystery" in result["ingredients_missing_nutrition"]
    assert all(v["value"] is None for v in result["nutrients"].values())
