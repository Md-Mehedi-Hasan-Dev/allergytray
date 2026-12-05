"""Dynamic ingredient and allergen registry — no hardcoded ingredient list."""
from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel, VersionedModel


class VerificationStatus(models.TextChoices):
    UNVERIFIED = "unverified", "Unverified"
    PENDING_REVIEW = "pending_review", "Pending review"
    VERIFIED = "verified", "Verified"
    REJECTED = "rejected", "Rejected"


class RelationshipType(models.TextChoices):
    DERIVED_FROM = "derived_from", "Derived from"
    CONTAINS = "contains", "Contains"
    MAY_CONTAIN = "may_contain", "May contain"
    SHARED_EQUIPMENT = "shared_manufacturing_equipment", "Shared manufacturing equipment"
    POSSIBLE_CROSS_CONTACT = "possible_cross_contact", "Possible cross-contact"
    CONFIRMED_ALLERGENIC_COMPONENT = "confirmed_allergenic_component", "Confirmed allergenic component"


class Ingredient(UUIDModel, VersionedModel):
    canonical_name = models.CharField(max_length=255, unique=True)
    normalized_name = models.CharField(max_length=255, db_index=True)
    description = models.TextField(blank=True, default="")
    category = models.CharField(max_length=128, blank=True, default="", db_index=True)
    parent_ingredient = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="children",
    )
    source = models.CharField(max_length=255, blank=True, default="")
    # tri-state allergen information (report 5.11): unknown | declared (components recorded) | documented_none
    allergen_info_status = models.CharField(max_length=20, default="unknown")
    verification_status = models.CharField(
        max_length=32, choices=VerificationStatus.choices, default=VerificationStatus.UNVERIFIED
    )
    is_active = models.BooleanField(default=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "ingredients"
        ordering = ["canonical_name"]
        indexes = [
            models.Index(fields=["normalized_name"]),
            models.Index(fields=["category", "verification_status"]),
        ]

    def __str__(self) -> str:
        return self.canonical_name


class IngredientSynonym(UUIDModel, TimeStampedModel):
    ingredient = models.ForeignKey(Ingredient, on_delete=models.CASCADE, related_name="synonyms")
    synonym = models.CharField(max_length=255)
    normalized_synonym = models.CharField(max_length=255, db_index=True)
    language = models.CharField(max_length=16, blank=True, default="en")
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "ingredient_synonyms"
        unique_together = ("ingredient", "normalized_synonym")


class IngredientRelationship(UUIDModel, VersionedModel):
    source_ingredient = models.ForeignKey(
        Ingredient, on_delete=models.CASCADE, related_name="outgoing_relationships"
    )
    target_ingredient = models.ForeignKey(
        Ingredient, on_delete=models.CASCADE, related_name="incoming_relationships"
    )
    relationship_type = models.CharField(max_length=64, choices=RelationshipType.choices)
    is_clinically_validated = models.BooleanField(default=False)
    creates_definitive_allergy_conflict = models.BooleanField(
        default=False,
        help_text="Only clinically validated relationships may set this True.",
    )
    provenance = models.TextField(blank=True, default="")
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    is_active = models.BooleanField(default=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "ingredient_relationships"
        constraints = [models.UniqueConstraint(fields=["source_ingredient", "target_ingredient", "relationship_type"], name="uniq_ingredient_relationship")]
        indexes = [
            models.Index(fields=["source_ingredient", "relationship_type", "is_active"]),
            models.Index(fields=["target_ingredient", "is_clinically_validated"]),
        ]

    def save(self, *args, **kwargs):
        # Safety: non-validated relationships cannot create definitive allergy conflicts
        if not self.is_clinically_validated:
            self.creates_definitive_allergy_conflict = False
        super().save(*args, **kwargs)


class IngredientComposition(UUIDModel, VersionedModel):
    parent_ingredient = models.ForeignKey(
        Ingredient, on_delete=models.CASCADE, related_name="compositions"
    )
    component_ingredient = models.ForeignKey(
        Ingredient, on_delete=models.CASCADE, related_name="used_in_compositions"
    )
    quantity = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True)
    unit = models.CharField(max_length=32, blank=True, default="")
    is_verified = models.BooleanField(default=False)
    notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "ingredient_compositions"
        unique_together = ("parent_ingredient", "component_ingredient")


class IngredientAllergenComponent(UUIDModel, TimeStampedModel):
    ingredient = models.ForeignKey(
        Ingredient, on_delete=models.CASCADE, related_name="allergen_components"
    )
    allergen_ingredient = models.ForeignKey(
        Ingredient, on_delete=models.CASCADE, related_name="allergen_of"
    )
    is_confirmed = models.BooleanField(default=False)
    notes = models.TextField(blank=True, default="")
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        db_table = "ingredient_allergen_components"
        unique_together = ("ingredient", "allergen_ingredient")


class IngredientSource(UUIDModel, TimeStampedModel):
    ingredient = models.ForeignKey(Ingredient, on_delete=models.CASCADE, related_name="sources")
    source_name = models.CharField(max_length=255)
    source_type = models.CharField(max_length=64, blank=True, default="")
    reference_url = models.URLField(blank=True, default="")
    citation = models.TextField(blank=True, default="")

    class Meta:
        db_table = "ingredient_sources"


class IngredientVerificationRecord(UUIDModel, TimeStampedModel):
    ingredient = models.ForeignKey(
        Ingredient, on_delete=models.CASCADE, related_name="verification_records"
    )
    previous_status = models.CharField(max_length=32)
    new_status = models.CharField(max_length=32)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "ingredient_verification_records"
        ordering = ["-created_at"]
