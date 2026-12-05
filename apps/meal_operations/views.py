from django.shortcuts import get_object_or_404
from rest_framework import generics, serializers, status, views

from apps.accounts.exceptions import DomainError, success_response
from apps.accounts.permissions import CARE_TEAM, KITCHEN, RoleAccess
from apps.audit.services import write_audit
from apps.diet_planning.models import DietPlan, DietPlanState
from apps.ingredients.models import Ingredient
from apps.meal_operations.models import MealOrder, MealOrderState
from apps.meal_operations.services import advance_order, propose_substitution
from apps.meal_operations.state_machines import MealOrderStateMachine
from apps.verification.services import current_version

ORDER_ROLES = CARE_TEAM + ("kitchen",)


class MealOrderSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()
    ward = serializers.CharField(source="patient.ward", read_only=True)
    bed = serializers.CharField(source="patient.bed_number", read_only=True)
    meal_name = serializers.CharField(source="meal.name", read_only=True)
    category = serializers.CharField(source="meal.category", read_only=True)
    next_states = serializers.SerializerMethodField()
    cleared_by_name = serializers.SerializerMethodField()

    class Meta:
        model = MealOrder
        fields = "__all__"
        read_only_fields = ("id", "status", "verified_recipe_version", "meal_version", "cleared_by", "clearance_note", "record_version", "created_at", "updated_at")

    def get_patient_name(self, o):
        return f"{o.patient.first_name} {o.patient.last_name}"

    def get_cleared_by_name(self, o):
        return (o.cleared_by.get_full_name() or o.cleared_by.email) if o.cleared_by_id else ""

    def get_next_states(self, o):
        return [str(x) for x in MealOrderStateMachine.allowed_transitions.get(o.status, [])]


class MealOrderListCreateView(generics.ListCreateAPIView):
    permission_classes = [RoleAccess]
    write_roles = ORDER_ROLES
    serializer_class = MealOrderSerializer
    filterset_fields = ("status", "service_date", "patient")

    def get_queryset(self):
        return MealOrder.objects.select_related("patient", "meal", "cleared_by").order_by("service_date", "meal__category", "patient__last_name")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        meal = serializer.validated_data["meal"]
        version = current_version(meal)
        if not version:
            raise DomainError("Meal has no current recipe version.")
        order = serializer.save(meal_version=version, verified_recipe_version=version.version_number)
        write_audit(action="meal_order.create", entity_type="meal_order", entity_id=order.id, request=request)
        return success_response(MealOrderSerializer(order).data, status_code=status.HTTP_201_CREATED)


class OrdersFromPlanView(views.APIView):
    """Create the day's orders from an ACTIVE (physician-approved) diet plan."""
    permission_classes = [RoleAccess]
    write_roles = KITCHEN + ("physician",)

    def post(self, request):
        plan = get_object_or_404(DietPlan, pk=request.data.get("plan_id"))
        if plan.status != DietPlanState.ACTIVE:
            raise DomainError("Orders can only be created from an ACTIVE (approved) plan.", status_code=409, code="plan_not_active")
        version = plan.versions.filter(is_current=True).first()
        created = []
        for row in version.meals.filter(service_date=request.data.get("date")).select_related("meal", "meal_version"):
            order, new = MealOrder.objects.get_or_create(patient=plan.patient, meal=row.meal, diet_plan_meal=row, service_date=row.service_date,
                                                         defaults={"meal_version": row.meal_version, "verified_recipe_version": row.meal_version.version_number, "notes": f"From plan: {plan.title}"})
            if new:
                created.append(order)
        write_audit(action="meal_order.from_plan", entity_type="diet_plan", entity_id=plan.id, request=request, details={"created": len(created)})
        return success_response({"created": len(created), "orders": MealOrderSerializer(created, many=True).data}, status_code=201)


class MealOrderTransitionView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = ORDER_ROLES

    def post(self, request, pk):
        order = get_object_or_404(MealOrder.objects.select_related("patient", "meal", "meal_version"), pk=pk)
        target = request.data.get("status")
        if target not in {c.value for c in MealOrderState}:
            raise DomainError("Unknown status")
        order = advance_order(order, request.user, target, request.data)
        order.refresh_from_db()
        write_audit(action="meal_order.transition", entity_type="meal_order", entity_id=order.id, request=request, details={"to": target, "now": order.status})
        return success_response(MealOrderSerializer(order).data)


class IngredientSubstitutionView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = ORDER_ROLES

    def post(self, request, pk):
        order = get_object_or_404(MealOrder.objects.select_related("patient", "meal", "meal_version"), pk=pk)
        original = get_object_or_404(Ingredient, pk=request.data.get("original_ingredient"))
        substitute = get_object_or_404(Ingredient, pk=request.data.get("substitute_ingredient"))
        out = propose_substitution(order, request.user, original, substitute, request.data.get("reason", ""))
        write_audit(action="meal_order.substitution", entity_type="meal_order", entity_id=order.id, request=request, details=out)
        return success_response(out)
