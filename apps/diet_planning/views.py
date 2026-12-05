from django.shortcuts import get_object_or_404
from rest_framework import generics, serializers, status, views

from apps.accounts.exceptions import DomainError, success_response
from apps.accounts.permissions import RoleAccess
from apps.accounts.utils import ctx_for
from apps.audit.services import write_audit
from apps.diet_planning.models import DietPlan, DietPlanApproval, DietPlanState
from apps.diet_planning.services import approve_plan, expire_due_plans, generate_diet_plan, goals_for, plan_is_stale, replace_plan_meal, verify_plan_meals
from apps.diet_planning.state_machines import DietPlanStateMachine
from apps.meals.models import Meal

PLANNERS = ("dietitian", "physician")
S = DietPlanState


class DietPlanSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()
    ward = serializers.CharField(source="patient.ward", read_only=True)
    bed = serializers.CharField(source="patient.bed_number", read_only=True)

    class Meta:
        model = DietPlan
        fields = "__all__"
        read_only_fields = ("id", "status", "current_version_number", "record_version", "created_by", "created_at", "updated_at")

    def get_patient_name(self, o):
        return f"{o.patient.first_name} {o.patient.last_name}"

    def validate(self, attrs):
        if attrs["end_date"] < attrs["start_date"]:
            raise serializers.ValidationError("end_date cannot be before start_date")
        if (attrs["end_date"] - attrs["start_date"]).days > 13:
            raise serializers.ValidationError("A plan can cover at most 14 days")
        return attrs


def _actions(plan, user):
    is_phys = user.has_role("physician")
    is_plan = user.has_role("dietitian") or is_phys
    st = plan.status
    return {"generate": is_plan and st in {S.DRAFT, S.GENERATED, S.DIETITIAN_REVIEW, S.MODIFICATION_REQUIRED, S.REJECTED},
            "edit": is_plan and st in {S.DIETITIAN_REVIEW, S.MODIFICATION_REQUIRED}, "submit": is_plan and st == S.DIETITIAN_REVIEW,
            "approve": is_phys and st in {S.SUBMITTED_FOR_DOCTOR, S.DOCTOR_REVIEW}, "reject": is_phys and st in {S.SUBMITTED_FOR_DOCTOR, S.DOCTOR_REVIEW},
            "suspend": is_phys and st == S.ACTIVE, "resume": is_phys and st == S.SUSPENDED}


def plan_detail(plan, user):
    plan.refresh_from_db()
    data = DietPlanSerializer(plan).data
    version = plan.versions.filter(is_current=True).first()
    days = {}
    if version:
        for m in version.meals.select_related("meal", "verification_run").order_by("service_date", "meal_category"):
            d = days.setdefault(m.service_date.isoformat(), {"date": m.service_date.isoformat(), "slots": []})
            run = m.verification_run
            d["slots"].append({"id": str(m.id), "slot": m.meal_category, "meal_id": str(m.meal_id), "meal": m.meal.name, "portion": float(m.portion_multiplier),
                               "classification": m.verification_classification, "headline": run.headline if run else "", "run_id": str(run.id) if run else None, "notes": m.notes})
    snap = version.snapshot if version else {}
    totals = version.nutrition_totals if version else {}
    ordered = [days[k] for k in sorted(days)]
    for i, d in enumerate(ordered):
        d["totals"] = totals.get(str(i), {})
    g = goals_for(plan.patient)
    data.update({
        "patient": {"id": str(plan.patient_id), "name": f"{plan.patient.first_name} {plan.patient.last_name}", "ward": plan.patient.ward, "bed": plan.patient.bed_number,
                    "allergy_status": plan.patient.allergy_documentation_status, "allergy_profile_state": plan.patient.allergy_profile_state},
        "days": ordered, "generation": {k: snap.get(k) for k in ("solver", "status", "explanation", "diagnostics", "goal_notes", "hard_limits", "slots", "allow_warning")},
        "goals": [{"code": x.code, "target": x.target, "min": x.min, "max": x.max} for x in g["goals"]], "stale": plan_is_stale(plan), "actions": _actions(plan, user),
        "approvals": [{"decision": a.decision, "by": (a.decided_by.get_full_name() or a.decided_by.email) if a.decided_by_id else "", "notes": a.notes,
                       "at": a.created_at.isoformat(), "plan_version": a.plan_version_number} for a in plan.approvals.select_related("decided_by")],
        "revisions": [{"summary": r.summary, "at": r.created_at.isoformat(), "details": r.details} for r in plan.revisions.all()[:30]]})
    return data


class DietPlanListCreateView(generics.ListCreateAPIView):
    permission_classes = [RoleAccess]
    write_roles = PLANNERS
    serializer_class = DietPlanSerializer
    filterset_fields = ("patient", "status", "plan_type")

    def get_queryset(self):
        expire_due_plans()
        return DietPlan.objects.select_related("patient").order_by("-created_at")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        plan = serializer.save(created_by=request.user)
        write_audit(action="diet_plan.create", entity_type="diet_plan", entity_id=plan.id, request=request)
        return success_response(DietPlanSerializer(plan).data, status_code=status.HTTP_201_CREATED)


class DietPlanDetailView(views.APIView):
    def get(self, request, pk):
        return success_response(plan_detail(get_object_or_404(DietPlan.objects.select_related("patient"), pk=pk), request.user))


class DietPlanGenerateView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = PLANNERS

    def post(self, request, pk):
        plan = get_object_or_404(DietPlan, pk=pk)
        portions = [float(p) for p in request.data.get("portions", [1.0])] if request.data.get("portions") else None
        plan = generate_diet_plan(plan, request.user, slots=request.data.get("slots"), allow_warning=bool(request.data.get("allow_warning")), portions=portions)
        write_audit(action="diet_plan.generate", entity_type="diet_plan", entity_id=plan.id, request=request)
        return success_response(plan_detail(plan, request.user))


class DietPlanReplaceMealView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = PLANNERS

    def post(self, request, pk, row_id):
        plan = get_object_or_404(DietPlan, pk=pk)
        meal = get_object_or_404(Meal, pk=request.data.get("meal_id"))
        replace_plan_meal(plan, row_id, meal, request.user, request.data.get("notes", ""))
        write_audit(action="diet_plan.replace_meal", entity_type="diet_plan", entity_id=plan.id, request=request)
        return success_response(plan_detail(plan, request.user))


class DietPlanReverifyView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = PLANNERS + ("admin",)  # re-checking changes nothing clinical
    def post(self, request, pk):
        return success_response(verify_plan_meals(get_object_or_404(DietPlan, pk=pk)))


class DietPlanSubmitView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = PLANNERS

    def post(self, request, pk):
        plan = get_object_or_404(DietPlan, pk=pk)
        check = verify_plan_meals(plan)
        if check["unsafe"]:
            raise DomainError("This plan contains meals that are not safe for the patient. Fix them before submitting.", code="unsafe_meals", status_code=409, details={"meals": check["unsafe"]})
        DietPlanStateMachine(plan).transition(S.SUBMITTED_FOR_DOCTOR, ctx_for(request.user, request.data.get("reason", "submitted")))
        plan.dietitian_notes = request.data.get("notes", plan.dietitian_notes)
        plan.save(update_fields=["dietitian_notes", "updated_at"])
        write_audit(action="diet_plan.submit", entity_type="diet_plan", entity_id=plan.id, request=request)
        return success_response(plan_detail(plan, request.user))


class DietPlanApproveView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = ("physician",)

    def post(self, request, pk):
        plan = approve_plan(get_object_or_404(DietPlan, pk=pk), request.user, notes=request.data.get("notes", ""), acknowledge_warnings=bool(request.data.get("acknowledge_warnings")))
        write_audit(action="diet_plan.approve", entity_type="diet_plan", entity_id=plan.id, request=request)
        return success_response(plan_detail(plan, request.user))


class DietPlanRejectView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = ("physician",)

    def post(self, request, pk):
        plan = get_object_or_404(DietPlan, pk=pk)
        decision = request.data.get("decision", "rejected")
        if decision not in {"rejected", "modification_required"}:
            raise DomainError("decision must be rejected or modification_required")
        if not (request.data.get("notes") or "").strip():
            raise DomainError("A reason is required when returning or rejecting a plan.")
        ctx = ctx_for(request.user, request.data["notes"])
        if plan.status == S.SUBMITTED_FOR_DOCTOR:
            DietPlanStateMachine(plan).transition(S.DOCTOR_REVIEW, ctx)
        DietPlanStateMachine(plan).transition(S.MODIFICATION_REQUIRED if decision == "modification_required" else S.REJECTED, ctx)
        DietPlanApproval.objects.create(diet_plan=plan, decision=decision, decided_by=request.user, notes=request.data["notes"],
                                        patient_profile_version=plan.patient.record_version, plan_version_number=plan.current_version_number)
        write_audit(action="diet_plan.reject", entity_type="diet_plan", entity_id=plan.id, request=request, details={"decision": decision})
        return success_response(plan_detail(plan, request.user))


class DietPlanResumeView(views.APIView):
    """SUSPENDED -> ACTIVE (physician). The plan is re-verified first; unsafe meals block the resume."""
    permission_classes = [RoleAccess]
    write_roles = ("physician",)

    def post(self, request, pk):
        plan = get_object_or_404(DietPlan, pk=pk)
        check = verify_plan_meals(plan, persist=True, actor=request.user)
        if check["unsafe"]:
            raise DomainError("The plan still contains meals that are not safe for this patient.", code="unsafe_meals", status_code=409, details={"meals": check["unsafe"]})
        DietPlanStateMachine(plan).transition(S.ACTIVE, ctx_for(request.user, request.data.get("reason", "resumed")))
        write_audit(action="diet_plan.resume", entity_type="diet_plan", entity_id=plan.id, request=request)
        return success_response(plan_detail(plan, request.user))


class DietPlanSuspendView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = ("physician",)

    def post(self, request, pk):
        plan = get_object_or_404(DietPlan, pk=pk)
        DietPlanStateMachine(plan).transition(S.SUSPENDED, ctx_for(request.user, request.data.get("reason", "suspended")))
        write_audit(action="diet_plan.suspend", entity_type="diet_plan", entity_id=plan.id, request=request)
        return success_response(plan_detail(plan, request.user))
