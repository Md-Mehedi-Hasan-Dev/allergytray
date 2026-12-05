from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import generics, serializers, views

from apps.accounts.exceptions import DomainError, success_response
from apps.accounts.permissions import CLINICIANS, RoleAccess
from apps.audit.services import write_audit
from apps.ingredients.models import Ingredient
from apps.meals.models import Meal
from apps.nutrition.calculations import calculate_meal_nutrition
from apps.nutrition.models import IngredientNutrition, Nutrient
from apps.nutrition.quality import ingredient_values_per_100, quality_problems
from apps.patients.models import Patient
from apps.patients.serializers import PatientNutritionTargetSerializer
from apps.tracking.summary import summarize_day


class PatientNutritionTargetsView(views.APIView):
    def get(self, request, patient_id):
        patient = get_object_or_404(Patient, pk=patient_id)
        return success_response(PatientNutritionTargetSerializer(patient.nutrition_targets.filter(is_active=True), many=True).data)


class MealNutritionView(views.APIView):
    def get(self, request, meal_id):
        meal = get_object_or_404(Meal, pk=meal_id)
        version = meal.versions.filter(is_current=True).select_related("recipe").first()
        if not version or not hasattr(version, "recipe"):
            return success_response({"overall_status": "UNKNOWN", "nutrients": {}, "reason": "No recipe"})
        return success_response(calculate_meal_nutrition(version.recipe.ingredients.select_related("ingredient")))


class PatientDailyIntakeView(views.APIView):
    def get(self, request, patient_id):
        patient = get_object_or_404(Patient, pk=patient_id)
        day = parse_date(request.query_params.get("date") or timezone.localdate().isoformat())
        if day is None:
            raise DomainError("date must be YYYY-MM-DD")
        s = summarize_day(patient, day)
        return success_response({"date": s["date"], "nutrients": s["nutrients"], "targets": s["targets"]})


class NutrientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Nutrient
        fields = ("id", "code", "name", "unit", "description", "is_active")


class NutrientListCreateView(generics.ListCreateAPIView):
    permission_classes = [RoleAccess]
    write_roles = CLINICIANS
    serializer_class = NutrientSerializer
    pagination_class = None
    queryset = Nutrient.objects.filter(is_active=True).order_by("code")

    def list(self, request, *a, **k):
        return success_response(self.get_serializer(self.get_queryset(), many=True).data)

    def create(self, request, *a, **k):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        return success_response(NutrientSerializer(ser.save()).data, status_code=201)


class IngredientNutritionSerializer(serializers.ModelSerializer):
    nutrient_code = serializers.CharField(source="nutrient.code", read_only=True)
    nutrient_name = serializers.CharField(source="nutrient.name", read_only=True)
    unit = serializers.CharField(source="nutrient.unit", read_only=True)

    class Meta:
        model = IngredientNutrition
        fields = ("id", "ingredient", "nutrient", "nutrient_code", "nutrient_name", "unit", "nutrient_value", "reference_quantity", "reference_unit",
                  "state", "preparation_method", "verification_status")
        read_only_fields = ("id", "verification_status")


class IngredientNutritionListCreateView(generics.ListCreateAPIView):
    """A new row is always 'unverified'. Rows that fail the quality gate (kJ-as-kcal, impossible values) are reported."""
    permission_classes = [RoleAccess]
    write_roles = CLINICIANS
    serializer_class = IngredientNutritionSerializer
    filterset_fields = ("ingredient", "nutrient")

    def get_queryset(self):
        return IngredientNutrition.objects.select_related("nutrient").order_by("ingredient_id", "nutrient__code")

    def create(self, request, *a, **k):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        obj, _ = IngredientNutrition.objects.update_or_create(
            ingredient=ser.validated_data["ingredient"], nutrient=ser.validated_data["nutrient"], state=ser.validated_data.get("state", "raw"),
            preparation_method=ser.validated_data.get("preparation_method", ""), reference_unit=ser.validated_data.get("reference_unit", "g"),
            defaults={"nutrient_value": ser.validated_data["nutrient_value"], "reference_quantity": ser.validated_data.get("reference_quantity", 100),
                      "verification_status": "unverified"})
        problems = quality_problems(ingredient_values_per_100(IngredientNutrition.objects.filter(ingredient=obj.ingredient).select_related("nutrient")))
        write_audit(action="nutrition.ingredient_value", entity_type="ingredient_nutrition", entity_id=obj.id, request=request, details={"quality_problems": problems})
        return success_response({**IngredientNutritionSerializer(obj).data, "quality_problems": problems}, status_code=201)


class IngredientNutritionVerifyView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = ("physician", "dietitian")

    def post(self, request, ingredient_id):
        ing = get_object_or_404(Ingredient, pk=ingredient_id)
        rows = IngredientNutrition.objects.filter(ingredient=ing).select_related("nutrient")
        problems = quality_problems(ingredient_values_per_100(rows))
        if problems:
            raise DomainError("Cannot verify nutrition data with quality problems: " + "; ".join(problems), code="quality_problem")
        n = rows.update(verification_status="verified")
        write_audit(action="nutrition.verify", entity_type="ingredient", entity_id=ing.id, request=request, details={"rows": n})
        return success_response({"verified_rows": n})
