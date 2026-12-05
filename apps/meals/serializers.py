from django.db import transaction
from rest_framework import serializers

from apps.meals.models import (
    CrossContactDeclaration,
    Meal,
    MealVersion,
    Recipe,
    RecipeIngredient,
)


class RecipeIngredientSerializer(serializers.ModelSerializer):
    ingredient_name = serializers.CharField(source="ingredient.canonical_name", read_only=True)

    class Meta:
        model = RecipeIngredient
        fields = (
            "id",
            "recipe",
            "ingredient",
            "ingredient_name",
            "quantity",
            "unit",
            "preparation_note",
            "is_optional",
            "sort_order",
        )
        read_only_fields = ("id",)


class CrossContactDeclarationSerializer(serializers.ModelSerializer):
    class Meta:
        model = CrossContactDeclaration
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")


class MealVersionSerializer(serializers.ModelSerializer):
    ingredients = serializers.SerializerMethodField()
    cross_contact_declarations = CrossContactDeclarationSerializer(many=True, read_only=True)

    class Meta:
        model = MealVersion
        fields = "__all__"
        read_only_fields = ("id", "record_version", "created_at", "updated_at")

    def get_ingredients(self, obj):
        if hasattr(obj, "recipe"):
            return RecipeIngredientSerializer(obj.recipe.ingredients.select_related("ingredient"), many=True).data
        return []


class MealSerializer(serializers.ModelSerializer):
    current_version = serializers.SerializerMethodField()

    class Meta:
        model = Meal
        fields = (
            "id",
            "name",
            "description",
            "category",
            "status",
            "is_available",
            "is_active",
            "current_version_number",
            "metadata",
            "record_version",
            "created_at",
            "updated_at",
            "current_version",
        )
        read_only_fields = ("id", "status", "current_version_number", "record_version", "created_at", "updated_at")

    def get_current_version(self, obj):
        version = obj.versions.filter(is_current=True).first()
        return MealVersionSerializer(version).data if version else None


class MealCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    category = serializers.CharField()
    serving_size = serializers.CharField(required=False, allow_blank=True, default="")
    preparation_instructions = serializers.CharField(required=False, allow_blank=True, default="")
    cooking_method = serializers.CharField(required=False, allow_blank=True, default="")
    ingredients = serializers.ListField(child=serializers.DictField(), required=False, default=list)

    @transaction.atomic
    def create(self, validated_data):
        ingredients = validated_data.pop("ingredients", [])
        meal = Meal.objects.create(
            name=validated_data["name"],
            description=validated_data.get("description", ""),
            category=validated_data["category"],
        )
        version = MealVersion.objects.create(
            meal=meal,
            version_number=1,
            serving_size=validated_data.get("serving_size", ""),
            preparation_instructions=validated_data.get("preparation_instructions", ""),
            cooking_method=validated_data.get("cooking_method", ""),
            created_by=self.context["request"].user if self.context.get("request") else None,
        )
        recipe = Recipe.objects.create(meal_version=version, name=f"{meal.name} recipe v1")
        for idx, item in enumerate(ingredients):
            RecipeIngredient.objects.create(
                recipe=recipe,
                ingredient_id=item["ingredient"],
                quantity=item["quantity"],
                unit=item["unit"],
                preparation_note=item.get("preparation_note", ""),
                sort_order=idx,
            )
        if not ingredients:
            meal.status = "INGREDIENTS_INCOMPLETE"
        else:
            meal.status = "READY_FOR_VERIFICATION"
        meal.save(update_fields=["status", "updated_at"])
        return meal
