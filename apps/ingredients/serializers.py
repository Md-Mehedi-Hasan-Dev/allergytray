from rest_framework import serializers

from apps.ingredients.models import (
    Ingredient,
    IngredientAllergenComponent,
    IngredientComposition,
    IngredientRelationship,
    IngredientSource,
    IngredientSynonym,
)
from apps.ingredients.normalization import normalize_ingredient_text


class IngredientSynonymSerializer(serializers.ModelSerializer):
    class Meta:
        model = IngredientSynonym
        fields = ("id", "ingredient", "synonym", "normalized_synonym", "language", "is_active")
        read_only_fields = ("id", "normalized_synonym")


class IngredientRelationshipSerializer(serializers.ModelSerializer):
    source_name = serializers.CharField(source="source_ingredient.canonical_name", read_only=True)
    target_name = serializers.CharField(source="target_ingredient.canonical_name", read_only=True)

    class Meta:
        model = IngredientRelationship
        fields = "__all__"
        read_only_fields = ("id", "record_version", "created_at", "updated_at", "creates_definitive_allergy_conflict", "approved_by", "is_clinically_validated")


class IngredientCompositionSerializer(serializers.ModelSerializer):
    class Meta:
        model = IngredientComposition
        fields = "__all__"
        read_only_fields = ("id", "record_version", "created_at", "updated_at")


class IngredientAllergenComponentSerializer(serializers.ModelSerializer):
    ingredient_name = serializers.CharField(source="ingredient.canonical_name", read_only=True)
    allergen_name = serializers.CharField(source="allergen_ingredient.canonical_name", read_only=True)

    class Meta:
        model = IngredientAllergenComponent
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at", "is_confirmed", "verified_by")


class IngredientSourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = IngredientSource
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")


class IngredientSerializer(serializers.ModelSerializer):
    synonyms = IngredientSynonymSerializer(many=True, read_only=True)
    parent_name = serializers.CharField(source="parent_ingredient.canonical_name", read_only=True, default=None)

    class Meta:
        model = Ingredient
        fields = (
            "id",
            "canonical_name",
            "normalized_name",
            "description",
            "category",
            "parent_ingredient",
            "source",
            "verification_status",
            "is_active",
            "metadata",
            "record_version",
            "created_at",
            "updated_at",
            "synonyms",
            "parent_name",
            "allergen_info_status",
        )
        # verification and allergen-info status change ONLY through dedicated clinical endpoints, never by a plain edit
        read_only_fields = ("id", "normalized_name", "record_version", "created_at", "updated_at", "verification_status", "allergen_info_status")

    def create(self, validated_data):
        validated_data["normalized_name"] = normalize_ingredient_text(validated_data["canonical_name"])
        return super().create(validated_data)

    def update(self, instance, validated_data):
        if "canonical_name" in validated_data:
            validated_data["normalized_name"] = normalize_ingredient_text(validated_data["canonical_name"])
        return super().update(instance, validated_data)


class IngredientNormalizeSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
