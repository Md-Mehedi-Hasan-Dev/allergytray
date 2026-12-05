from django.db import transaction
from django.shortcuts import get_object_or_404
from django.urls import path
from rest_framework import generics, serializers, views

from apps.accounts.exceptions import DomainError, success_response
from apps.accounts.permissions import CLINICIANS, RoleAccess
from apps.audit.services import write_audit
from apps.clinical_rules.models import RuleApprovalRecord
from apps.meals.models import Meal
from apps.patients.models import Patient
from apps.patients.services import after_profile_change
from apps.therapeutic_diets.models import PatientTherapeuticDiet, TherapeuticDiet, TherapeuticDietConstraint
from apps.therapeutic_diets.rule_interpreter import evaluate_safe, validate_expression

VALID_SCOPES = {"per_ingredient", "per_meal", "per_serving", "daily", "weekly"}


def check_expression(expr):
    problems = validate_expression(expr)
    if problems:
        raise DomainError("Rule expression is invalid: " + "; ".join(problems), code="invalid_expression", details=problems)


class TherapeuticDietConstraintSerializer(serializers.ModelSerializer):
    class Meta:
        model = TherapeuticDietConstraint
        fields = "__all__"
        read_only_fields = ("id", "record_version", "created_at", "updated_at")

    def validate_scope(self, v):
        if v not in VALID_SCOPES:
            raise serializers.ValidationError(f"scope must be one of {sorted(VALID_SCOPES)}")
        return v

    def validate_severity(self, v):
        if v not in {"critical", "warning"}:
            raise serializers.ValidationError("severity must be critical or warning")
        return v


class TherapeuticDietSerializer(serializers.ModelSerializer):
    constraints = serializers.SerializerMethodField()

    class Meta:
        model = TherapeuticDiet
        fields = "__all__"
        read_only_fields = ("id", "record_version", "created_at", "updated_at")

    def get_constraints(self, obj):
        return TherapeuticDietConstraintSerializer(obj.constraints.filter(is_active=True), many=True).data


class TherapeuticDietListCreateView(generics.ListCreateAPIView):
    permission_classes = [RoleAccess]
    write_roles = CLINICIANS
    serializer_class = TherapeuticDietSerializer
    pagination_class = None

    def get_queryset(self):
        return TherapeuticDiet.objects.filter(is_active=True).prefetch_related("constraints").order_by("name")

    def list(self, request, *args, **kwargs):
        return success_response(self.get_serializer(self.get_queryset(), many=True).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = serializer.save()
        write_audit(action="diet.create", entity_type="therapeutic_diet", entity_id=obj.id, request=request)
        return success_response(self.get_serializer(obj).data, status_code=201)


class ConstraintListCreateView(generics.ListCreateAPIView):
    permission_classes = [RoleAccess]
    write_roles = CLINICIANS
    serializer_class = TherapeuticDietConstraintSerializer
    filterset_fields = ("diet", "scope", "severity")
    pagination_class = None

    def get_queryset(self):
        return TherapeuticDietConstraint.objects.filter(is_active=True)

    def list(self, request, *args, **kwargs):
        return success_response(self.get_serializer(self.filter_queryset(self.get_queryset()), many=True).data)

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        check_expression(serializer.validated_data["expression"])
        obj = serializer.save()
        RuleApprovalRecord.objects.create(entity_type="therapeutic_diet_constraint", entity_id=obj.id, approved_by=request.user, notes=request.data.get("notes", ""),
                                          snapshot={"expression": obj.expression, "severity": obj.severity, "scope": obj.scope})
        write_audit(action="diet.constraint.create", entity_type="therapeutic_diet_constraint", entity_id=obj.id, request=request)
        return success_response(self.get_serializer(obj).data, status_code=201)


class ConstraintDetailView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [RoleAccess]
    write_roles = CLINICIANS
    queryset = TherapeuticDietConstraint.objects.all()
    serializer_class = TherapeuticDietConstraintSerializer
    http_method_names = ["get", "patch", "delete", "head", "options"]

    @transaction.atomic
    def patch(self, request, *a, **k):
        obj = self.get_object()
        ser = self.get_serializer(obj, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        if "expression" in ser.validated_data:
            check_expression(ser.validated_data["expression"])
        obj = ser.save()
        obj.bump_version()
        obj.save()
        RuleApprovalRecord.objects.create(entity_type="therapeutic_diet_constraint", entity_id=obj.id, approved_by=request.user, notes="edited",
                                          snapshot={"expression": obj.expression, "severity": obj.severity, "scope": obj.scope})
        write_audit(action="diet.constraint.update", entity_type="therapeutic_diet_constraint", entity_id=obj.id, request=request)
        return success_response(self.get_serializer(obj).data)

    def delete(self, request, *a, **k):
        obj = self.get_object()
        obj.is_active = False
        obj.save(update_fields=["is_active", "updated_at"])
        write_audit(action="diet.constraint.deactivate", entity_type="therapeutic_diet_constraint", entity_id=obj.id, request=request)
        return success_response({"deactivated": True})


class RuleTestView(views.APIView):
    """Try an expression against a real meal. Shows TRUE / FALSE / UNKNOWN and the evaluation trace."""

    def post(self, request):
        from apps.verification.services import meal_rule_context
        expr = request.data.get("expression")
        check_expression(expr)
        meal = get_object_or_404(Meal, pk=request.data.get("meal_id"))
        result, trace, err = evaluate_safe(expr, meal_rule_context(meal))
        return success_response({"result": result.value, "trace": trace, "error": err,
                                 "meaning": {"TRUE": "The meal complies.", "FALSE": "The meal violates the rule.", "UNKNOWN": "Cannot be decided: data are missing or incomplete."}[result.value]})


class PatientDietListCreateView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = ("physician", "dietitian")

    def get(self, request, patient_id):
        rows = PatientTherapeuticDiet.objects.filter(patient_id=patient_id, is_active=True).select_related("diet")
        return success_response([{"id": str(a.id), "diet_id": str(a.diet_id), "code": a.diet.code, "name": a.diet.name, "notes": a.notes} for a in rows])

    def post(self, request, patient_id):
        patient = get_object_or_404(Patient, pk=patient_id)
        diet = get_object_or_404(TherapeuticDiet, pk=request.data.get("diet"))
        if PatientTherapeuticDiet.objects.filter(patient=patient, diet=diet, is_active=True).exists():
            raise DomainError("This diet is already assigned.", status_code=409, code="already_exists")
        a = PatientTherapeuticDiet.objects.create(patient=patient, diet=diet, prescribed_by=request.user, notes=request.data.get("notes", ""))
        outcome = after_profile_change(patient, request=request, reason=f"diet {diet.code} assigned")
        write_audit(action="patient.diet.assign", entity_type="patient_diet", entity_id=a.id, request=request)
        return success_response({"id": str(a.id), "diet_id": str(diet.id), "code": diet.code, "name": diet.name, "reverification": outcome}, status_code=201)


class PatientDietDetailView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = ("physician", "dietitian")

    def delete(self, request, pk):
        a = get_object_or_404(PatientTherapeuticDiet, pk=pk)
        a.is_active = False
        a.save(update_fields=["is_active", "updated_at"])
        outcome = after_profile_change(a.patient, request=request, reason="diet unassigned")
        write_audit(action="patient.diet.unassign", entity_type="patient_diet", entity_id=a.id, request=request)
        return success_response({"reverification": outcome})


urlpatterns = [
    path("therapeutic-diets/", TherapeuticDietListCreateView.as_view()),
    path("therapeutic-diet-constraints/", ConstraintListCreateView.as_view()),
    path("therapeutic-diet-constraints/<uuid:pk>/", ConstraintDetailView.as_view()),
    path("rules/test/", RuleTestView.as_view()),
    path("patients/<uuid:patient_id>/diets/", PatientDietListCreateView.as_view()),
    path("patient-diets/<uuid:pk>/", PatientDietDetailView.as_view()),
]
