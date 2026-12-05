"""Meal and recipe management with versioning."""
from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel, VersionedModel


class MealCategory(models.TextChoices):
    BREAKFAST = "breakfast", "Breakfast"
    MORNING_SNACK = "morning_snack", "Morning snack"
    LUNCH = "lunch", "Lunch"
    AFTERNOON_SNACK = "afternoon_snack", "Afternoon snack"
    DINNER = "dinner", "Dinner"
    NIGHT_SNACK = "night_snack", "Night snack"
    THERAPEUTIC = "therapeutic", "Therapeutic meals"


class MealState(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    INGREDIENTS_INCOMPLETE = "INGREDIENTS_INCOMPLETE", "Ingredients incomplete"
    READY_FOR_VERIFICATION = "READY_FOR_VERIFICATION", "Ready for verification"
    VERIFYING = "VERIFYING", "Verifying"
    SAFE = "SAFE", "Safe"
    WARNING = "WARNING", "Warning"
    UNSAFE = "UNSAFE", "Unsafe"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    ARCHIVED = "ARCHIVED", "Archived"


class Meal(UUIDModel, VersionedModel):
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    category = models.CharField(max_length=32, choices=MealCategory.choices)
    status = models.CharField(max_length=32, choices=MealState.choices, default=MealState.DRAFT)
    is_available = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    current_version_number = models.PositiveIntegerField(default=1)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "meals"
        ordering = ["name"]


class MealVersion(UUIDModel, VersionedModel):
    meal = models.ForeignKey(Meal, on_delete=models.CASCADE, related_name="versions")
    version_number = models.PositiveIntegerField()
    serving_size = models.CharField(max_length=64, blank=True, default="")
    preparation_instructions = models.TextField(blank=True, default="")
    cooking_method = models.CharField(max_length=128, blank=True, default="")
    nutritional_composition = models.JSONField(default=dict, blank=True)
    is_current = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    verification_invalidated = models.BooleanField(default=False)
    # A reviewer attests that the cross-contact declarations for this version are complete (possibly "none").
    # Without this, a meal with no declarations can never be SAFE: absence of information is not absence of risk.
    cross_contact_reviewed = models.BooleanField(default=False)
    cross_contact_reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    cross_contact_reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "meal_versions"
        unique_together = ("meal", "version_number")
        ordering = ["-version_number"]


class Recipe(UUIDModel, TimeStampedModel):
    meal_version = models.OneToOneField(MealVersion, on_delete=models.CASCADE, related_name="recipe")
    name = models.CharField(max_length=255, blank=True, default="")
    notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "recipes"


class RecipeIngredient(UUIDModel, TimeStampedModel):
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name="ingredients")
    ingredient = models.ForeignKey(
        "ingredients.Ingredient", on_delete=models.PROTECT, related_name="recipe_usages"
    )
    quantity = models.DecimalField(max_digits=14, decimal_places=6)
    unit = models.CharField(max_length=32)
    preparation_note = models.CharField(max_length=255, blank=True, default="")
    is_optional = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "recipe_ingredients"
        ordering = ["sort_order", "created_at"]


class MealPreparationMethod(UUIDModel, TimeStampedModel):
    meal_version = models.ForeignKey(MealVersion, on_delete=models.CASCADE, related_name="preparation_methods")
    method = models.CharField(max_length=128)
    details = models.TextField(blank=True, default="")

    class Meta:
        db_table = "meal_preparation_methods"


class CrossContactDeclaration(UUIDModel, TimeStampedModel):
    meal_version = models.ForeignKey(
        MealVersion, on_delete=models.CASCADE, related_name="cross_contact_declarations"
    )
    allergen_ingredient = models.ForeignKey(
        "ingredients.Ingredient", on_delete=models.PROTECT, related_name="cross_contact_declarations"
    )
    risk_level = models.CharField(max_length=32, default="possible")  # possible|significant|confirmed
    shared_equipment = models.BooleanField(default=False)
    declaration_text = models.TextField(blank=True, default="")
    is_verified = models.BooleanField(default=False)

    class Meta:
        db_table = "cross_contact_declarations"


class FoodSupplier(UUIDModel, TimeStampedModel):
    name = models.CharField(max_length=255, unique=True)
    contact = models.CharField(max_length=255, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "food_suppliers"
