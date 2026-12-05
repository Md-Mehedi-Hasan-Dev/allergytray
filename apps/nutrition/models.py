"""Dynamic nutrition database and measurement records."""
from __future__ import annotations

from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel, VersionedModel


class Nutrient(UUIDModel, TimeStampedModel):
    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=128)
    unit = models.CharField(max_length=32)
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "nutrients"
        ordering = ["code"]


class NutritionDataSource(UUIDModel, TimeStampedModel):
    name = models.CharField(max_length=255, unique=True)
    description = models.TextField(blank=True, default="")
    citation = models.TextField(blank=True, default="")

    class Meta:
        db_table = "nutrition_data_sources"


class IngredientNutrition(UUIDModel, VersionedModel):
    ingredient = models.ForeignKey(
        "ingredients.Ingredient", on_delete=models.CASCADE, related_name="nutrition_values"
    )
    nutrient = models.ForeignKey(Nutrient, on_delete=models.CASCADE, related_name="ingredient_values")
    nutrient_value = models.DecimalField(max_digits=14, decimal_places=6)
    reference_quantity = models.DecimalField(max_digits=14, decimal_places=6, default=100)
    reference_unit = models.CharField(max_length=32, default="g")
    state = models.CharField(max_length=32, default="raw")  # raw|cooked
    preparation_method = models.CharField(max_length=128, blank=True, default="")
    source = models.ForeignKey(
        NutritionDataSource, on_delete=models.SET_NULL, null=True, blank=True, related_name="ingredient_nutrition"
    )
    verification_status = models.CharField(max_length=32, default="unverified")
    cooking_yield_factor = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    edible_portion_factor = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    retention_factor = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)

    class Meta:
        db_table = "ingredient_nutrition"
        unique_together = ("ingredient", "nutrient", "state", "preparation_method", "reference_unit")


class MealNutrition(UUIDModel, TimeStampedModel):
    meal_version = models.ForeignKey(
        "meals.MealVersion", on_delete=models.CASCADE, related_name="nutrition_totals"
    )
    nutrient = models.ForeignKey(Nutrient, on_delete=models.CASCADE)
    total_value = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True)
    unit = models.CharField(max_length=32)
    status = models.CharField(max_length=32, default="UNKNOWN")  # VERIFIED|ESTIMATED|INCOMPLETE|UNKNOWN
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "meal_nutrition"
        unique_together = ("meal_version", "nutrient")


class NutritionMeasurement(UUIDModel, TimeStampedModel):
    code = models.CharField(max_length=32, unique=True)
    from_unit = models.CharField(max_length=32)
    to_unit = models.CharField(max_length=32)
    factor = models.DecimalField(max_digits=18, decimal_places=10)

    class Meta:
        db_table = "nutrition_measurements"
