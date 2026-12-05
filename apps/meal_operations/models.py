from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel, VersionedModel


class MealOrderState(models.TextChoices):
    ORDERED = "ORDERED", "Ordered"
    SAFETY_RECHECK = "SAFETY_RECHECK", "Safety recheck"
    CLEARED_FOR_PREPARATION = "CLEARED_FOR_PREPARATION", "Cleared for preparation"
    PREPARING = "PREPARING", "Preparing"
    PREPARATION_COMPLETED = "PREPARATION_COMPLETED", "Preparation completed"
    FINAL_VERIFICATION = "FINAL_VERIFICATION", "Final verification"
    READY_FOR_DELIVERY = "READY_FOR_DELIVERY", "Ready for delivery"
    DELIVERED = "DELIVERED", "Delivered"
    CONSUMED = "CONSUMED", "Consumed"
    PARTIALLY_CONSUMED = "PARTIALLY_CONSUMED", "Partially consumed"
    REJECTED = "REJECTED", "Rejected"
    CANCELLED = "CANCELLED", "Cancelled"
    ESCALATED = "ESCALATED", "Escalated"


class MealOrder(UUIDModel, VersionedModel):
    patient = models.ForeignKey("patients.Patient", on_delete=models.CASCADE, related_name="meal_orders")
    meal = models.ForeignKey("meals.Meal", on_delete=models.PROTECT)
    meal_version = models.ForeignKey("meals.MealVersion", on_delete=models.PROTECT)
    diet_plan_meal = models.ForeignKey(
        "diet_planning.DietPlanMeal", on_delete=models.SET_NULL, null=True, blank=True
    )
    service_date = models.DateField()
    status = models.CharField(max_length=32, choices=MealOrderState.choices, default=MealOrderState.ORDERED)
    verified_recipe_version = models.PositiveIntegerField()
    notes = models.TextField(blank=True, default="")
    # a WARNING meal may only be prepared after a physician/dietitian records a clearance with a reason
    cleared_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    clearance_note = models.TextField(blank=True, default="")

    class Meta:
        db_table = "meal_orders"
        ordering = ["-created_at"]


class MealPreparationRecord(UUIDModel, TimeStampedModel):
    meal_order = models.ForeignKey(MealOrder, on_delete=models.CASCADE, related_name="preparation_records")
    prepared_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "meal_preparation_records"


class MealDeliveryRecord(UUIDModel, TimeStampedModel):
    meal_order = models.ForeignKey(MealOrder, on_delete=models.CASCADE, related_name="delivery_records")
    delivered_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    delivered_at = models.DateTimeField()
    recipient_notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "meal_delivery_records"


class IngredientSubstitutionRecord(UUIDModel, TimeStampedModel):
    meal_order = models.ForeignKey(MealOrder, on_delete=models.CASCADE, related_name="substitutions")
    original_ingredient = models.ForeignKey(
        "ingredients.Ingredient", on_delete=models.PROTECT, related_name="substitution_originals"
    )
    substitute_ingredient = models.ForeignKey(
        "ingredients.Ingredient", on_delete=models.PROTECT, related_name="substitution_replacements"
    )
    reason = models.TextField()
    reverification_required = models.BooleanField(default=True)
    reverification_run = models.ForeignKey(
        "verification.VerificationRun", on_delete=models.SET_NULL, null=True, blank=True
    )
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        db_table = "ingredient_substitution_records"
