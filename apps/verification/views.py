from django.shortcuts import get_object_or_404
from rest_framework import generics, serializers, status, views

from apps.accounts.exceptions import success_response
from apps.accounts.permissions import RoleAccess
from apps.audit.services import write_audit
from apps.meals.models import Meal
from apps.patients.models import Patient
from apps.verification.models import VerificationFinding, VerificationRun
from apps.verification.services import is_stale, run_meal_verification

VERIFY_ROLES = ("physician", "dietitian", "nurse", "kitchen", "admin")


class VerificationRunSerializer(serializers.ModelSerializer):
    patient_id = serializers.UUIDField(source="request.patient_id", read_only=True)
    patient_name = serializers.SerializerMethodField()
    meal_id = serializers.UUIDField(source="request.meal_id", read_only=True)
    meal_name = serializers.CharField(source="request.meal.name", read_only=True)
    meal_version = serializers.IntegerField(source="request.meal_version.version_number", read_only=True)

    class Meta:
        model = VerificationRun
        fields = ("id", "request", "patient_id", "patient_name", "meal_id", "meal_name", "meal_version", "status", "classification", "headline", "explanation",
                  "report", "input_hash", "engine_version", "started_at", "completed_at", "error_message", "created_at")

    def get_patient_name(self, obj):
        p = obj.request.patient
        return f"{p.first_name} {p.last_name}"


class VerificationFindingSerializer(serializers.ModelSerializer):
    class Meta:
        model = VerificationFinding
        fields = "__all__"


class VerificationListView(generics.ListAPIView):
    """Recent verification runs. Filters: ?patient=<id>&meal=<id>&classification=UNSAFE"""
    serializer_class = VerificationRunSerializer

    def get_queryset(self):
        qs = VerificationRun.objects.select_related("request__patient", "request__meal", "request__meal_version")
        q = self.request.query_params
        if q.get("patient"):
            qs = qs.filter(request__patient_id=q["patient"])
        if q.get("meal"):
            qs = qs.filter(request__meal_id=q["meal"])
        if q.get("classification"):
            qs = qs.filter(classification=q["classification"].upper())
        return qs.order_by("-created_at")


class VerificationCheckView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = VERIFY_ROLES

    def post(self, request):
        patient = get_object_or_404(Patient, pk=request.data.get("patient_id"))
        meal = get_object_or_404(Meal, pk=request.data.get("meal_id"))
        run = run_meal_verification(patient=patient, meal=meal, requested_by=request.user)
        write_audit(action="verification.check", entity_type="verification_run", entity_id=run.id, request=request,
                    details={"classification": run.classification, "input_hash": run.input_hash})
        return success_response(VerificationRunSerializer(run).data, status_code=status.HTTP_201_CREATED)


class VerificationDetailView(views.APIView):
    def get(self, request, pk):
        run = get_object_or_404(VerificationRun.objects.select_related("request__patient", "request__meal", "request__meal_version"), pk=pk)
        data = VerificationRunSerializer(run).data
        data["stale"] = is_stale(run) if run.classification != "FAILED" else True
        return success_response(data)


class VerificationFindingsView(views.APIView):
    def get(self, request, pk):
        run = get_object_or_404(VerificationRun, pk=pk)
        return success_response({"classification": run.classification, "explanation": run.explanation,
                                 "findings": VerificationFindingSerializer(run.findings.all(), many=True).data,
                                 "rule_traces": list(run.rule_traces.values()), "stage_results": list(run.stage_results.values())})


class VerificationRecheckView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = VERIFY_ROLES

    def post(self, request, pk):
        old = get_object_or_404(VerificationRun.objects.select_related("request__patient", "request__meal"), pk=pk)
        old.status = "SUPERSEDED"
        old.save(update_fields=["status", "updated_at"])
        run = run_meal_verification(patient=old.request.patient, meal=old.request.meal, requested_by=request.user)
        write_audit(action="verification.recheck", entity_type="verification_run", entity_id=run.id, request=request)
        return success_response(VerificationRunSerializer(run).data, status_code=status.HTTP_201_CREATED)
