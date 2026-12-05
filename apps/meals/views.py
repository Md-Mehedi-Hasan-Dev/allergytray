from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics, status, views

from apps.accounts.exceptions import success_response
from apps.accounts.permissions import CLINICIANS, RoleAccess
from apps.audit.services import write_audit
from apps.common.state_machine import TransitionContext
from apps.meals.models import Meal, MealState, MealVersion, Recipe, RecipeIngredient
from apps.meals.serializers import MealCreateSerializer, MealSerializer, RecipeIngredientSerializer
from apps.meals.state_machines import MealStateMachine


class MealListCreateView(generics.ListCreateAPIView):
    permission_classes = [RoleAccess]
    write_roles = CLINICIANS  # recipes are written by dietitians, physicians and admins
    queryset = Meal.objects.filter(is_active=True).prefetch_related("versions__recipe__ingredients__ingredient")
    search_fields = ("name", "description", "category")
    filterset_fields = ("category", "status", "is_available")

    def get_serializer_class(self):
        if self.request.method == "POST":
            return MealCreateSerializer
        return MealSerializer

    def create(self, request, *args, **kwargs):
        serializer = MealCreateSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        meal = serializer.save()
        write_audit(action="meal.create", entity_type="meal", entity_id=meal.id, request=request)
        return success_response(MealSerializer(meal).data, status_code=status.HTTP_201_CREATED)

    def list(self, request, *args, **kwargs):
        return success_response(MealSerializer(self.filter_queryset(self.get_queryset()), many=True).data)


class MealDetailView(generics.RetrieveAPIView):
    queryset = Meal.objects.all()
    serializer_class = MealSerializer

    def retrieve(self, request, *args, **kwargs):
        return success_response(self.get_serializer(self.get_object()).data)


class MealAddIngredientsView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = CLINICIANS  # recipes are written by dietitians, physicians and admins
    @transaction.atomic
    def post(self, request, pk):
        meal = get_object_or_404(Meal, pk=pk)
        version = meal.versions.filter(is_current=True).select_for_update().first()
        if not version:
            return success_response(message="No current meal version", status_code=status.HTTP_400_BAD_REQUEST)
        recipe, _ = Recipe.objects.get_or_create(meal_version=version, defaults={"name": f"{meal.name} recipe"})
        created = []
        for item in request.data.get("ingredients", []):
            ri = RecipeIngredient.objects.create(
                recipe=recipe,
                ingredient_id=item["ingredient"],
                quantity=item["quantity"],
                unit=item["unit"],
                preparation_note=item.get("preparation_note", ""),
            )
            created.append(RecipeIngredientSerializer(ri).data)
        # Material modification invalidates prior verification
        version.verification_invalidated = True
        version.save(update_fields=["verification_invalidated", "updated_at"])
        if meal.status in {MealState.SAFE, MealState.WARNING, MealState.UNSAFE, MealState.APPROVED}:
            sm = MealStateMachine(meal)
            roles = request.user.role_names()
            sm.transition(
                MealState.READY_FOR_VERIFICATION,
                TransitionContext(
                    actor_id=request.user.id,
                    actor_role=roles[0] if roles else "user",
                    reason="Ingredient list modified; re-verification required",
                ),
            )
        elif meal.status == MealState.INGREDIENTS_INCOMPLETE and created:
            meal.status = MealState.READY_FOR_VERIFICATION
            meal.save(update_fields=["status", "updated_at"])
        write_audit(action="meal.add_ingredients", entity_type="meal", entity_id=meal.id, request=request)
        return success_response({"ingredients": created})


class MealCreateVersionView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = CLINICIANS  # recipes are written by dietitians, physicians and admins
    @transaction.atomic
    def post(self, request, pk):
        meal = get_object_or_404(Meal.objects.select_for_update(), pk=pk)
        current = meal.versions.filter(is_current=True).first()
        meal.versions.update(is_current=False)
        new_number = meal.current_version_number + 1
        version = MealVersion.objects.create(
            meal=meal,
            version_number=new_number,
            serving_size=request.data.get("serving_size", getattr(current, "serving_size", "")),
            preparation_instructions=request.data.get(
                "preparation_instructions", getattr(current, "preparation_instructions", "")
            ),
            cooking_method=request.data.get("cooking_method", getattr(current, "cooking_method", "")),
            created_by=request.user,
            is_current=True,
            verification_invalidated=True,
        )
        recipe = Recipe.objects.create(meal_version=version, name=f"{meal.name} recipe v{new_number}")
        if current and hasattr(current, "recipe"):
            for ri in current.recipe.ingredients.all():
                RecipeIngredient.objects.create(
                    recipe=recipe,
                    ingredient=ri.ingredient,
                    quantity=ri.quantity,
                    unit=ri.unit,
                    preparation_note=ri.preparation_note,
                    is_optional=ri.is_optional,
                    sort_order=ri.sort_order,
                )
        meal.current_version_number = new_number
        meal.status = MealState.READY_FOR_VERIFICATION
        meal.bump_version()
        meal.save()
        write_audit(action="meal.new_version", entity_type="meal", entity_id=meal.id, request=request)
        return success_response(MealSerializer(meal).data, status_code=status.HTTP_201_CREATED)
