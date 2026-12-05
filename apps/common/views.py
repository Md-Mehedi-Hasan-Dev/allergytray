"""Cross-cutting read endpoints: dashboard overview, audit trail, transition history, meal review decisions, reports."""
from __future__ import annotations

from collections import Counter
from datetime import timedelta

from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, serializers, views

from apps.accounts.exceptions import DomainError, success_response
from apps.accounts.permissions import AUDIT_READERS, CLINICIANS, RoleAccess
from apps.accounts.utils import ctx_for
from apps.audit.models import AuditLog
from apps.audit.services import write_audit
from apps.common.models import StateTransitionLog
from apps.diet_planning.models import DietPlan
from apps.meal_operations.models import MealOrder
from apps.meals.models import Meal, MealState
from apps.meals.state_machines import MealStateMachine
from apps.patients.models import Patient
from apps.tracking.models import AdverseReactionReport, ClinicalAlert
from apps.verification.models import VerificationRun

ACTIVE_ORDER_STATES = ["ORDERED", "SAFETY_RECHECK", "CLEARED_FOR_PREPARATION", "PREPARING", "PREPARATION_COMPLETED",
                       "FINAL_VERIFICATION", "READY_FOR_DELIVERY", "ESCALATED"]


class OverviewView(views.APIView):
    """Numbers for the home screen. Everyone signed in may read it."""

    def get(self, request):
        today = timezone.localdate()
        week_ago = timezone.now() - timedelta(days=7)
        runs = VerificationRun.objects.filter(created_at__gte=week_ago)
        verdicts = Counter(runs.values_list("classification", flat=True))
        plan_states = dict(DietPlan.objects.values_list("status").annotate(n=Count("id")))
        order_states = dict(MealOrder.objects.filter(service_date=today).values_list("status").annotate(n=Count("id")))
        open_alerts = ClinicalAlert.objects.filter(is_acknowledged=False)
        latest = VerificationRun.objects.select_related("request__patient", "request__meal_version__meal").order_by("-created_at")[:8]
        return success_response({
            "today": today.isoformat(),
            "patients": Patient.objects.count(),
            "patients_unverified_allergy": Patient.objects.exclude(allergy_profile_state="VERIFIED").count(),
            "meals": Meal.objects.filter(is_active=True).count(),
            "verifications_week": runs.count(),
            "verdicts_week": {k or "FAILED": v for k, v in verdicts.items()},
            "plans": plan_states,
            "plans_waiting_for_doctor": DietPlan.objects.filter(status__in=["SUBMITTED_FOR_DOCTOR", "DOCTOR_REVIEW"]).count(),
            "orders_today": order_states,
            "orders_active": MealOrder.objects.filter(status__in=ACTIVE_ORDER_STATES).count(),
            "open_alerts": open_alerts.count(),
            "critical_alerts": open_alerts.filter(severity="critical").count(),
            "recent_checks": [{
                "id": str(r.id), "patient": f"{r.request.patient.first_name} {r.request.patient.last_name}",
                "patient_id": str(r.request.patient_id), "meal": r.request.meal_version.meal.name, "classification": r.classification or "FAILED",
                "status": r.status, "created_at": r.created_at.isoformat()} for r in latest],
        })


class AuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = ("id", "created_at", "action", "entity_type", "entity_id", "actor_name", "request_method", "request_path", "success", "details")

    def get_actor_name(self, o):
        return o.actor.get_full_name() or o.actor.email if o.actor else "System"


class AuditLogListView(generics.ListAPIView):
    permission_classes = [RoleAccess]
    read_roles = AUDIT_READERS
    serializer_class = AuditLogSerializer
    search_fields = ("action", "entity_type", "entity_id")

    def get_queryset(self):
        qs = AuditLog.objects.select_related("actor").order_by("-created_at")
        for f in ("entity_type", "entity_id", "action"):
            if self.request.query_params.get(f):
                qs = qs.filter(**{f: self.request.query_params[f]})
        return qs


class TransitionSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = StateTransitionLog
        fields = ("id", "created_at", "entity_type", "entity_id", "previous_state", "new_state", "actor_name", "actor_role", "reason", "entity_version")

    def get_actor_name(self, o):
        return (o.actor.get_full_name() or o.actor.email) if o.actor else "System"


class TransitionListView(generics.ListAPIView):
    serializer_class = TransitionSerializer

    def get_queryset(self):
        qs = StateTransitionLog.objects.select_related("actor").order_by("-created_at")
        p = self.request.query_params
        if p.get("entity_type"):
            qs = qs.filter(entity_type=p["entity_type"])
        if p.get("entity_id"):
            qs = qs.filter(entity_id=p["entity_id"])
        return qs


class MealDecisionView(views.APIView):
    """Clinical review of a meal's latest verdict. UNSAFE can only be rejected; WARNING needs a written review."""
    permission_classes = [RoleAccess]
    write_roles = CLINICIANS

    def post(self, request, pk):
        meal = get_object_or_404(Meal, pk=pk)
        decision = request.data.get("decision")
        reason = (request.data.get("reason") or "").strip()
        target = {"approve": MealState.APPROVED, "reject": MealState.REJECTED, "archive": MealState.ARCHIVED,
                  "reopen": MealState.READY_FOR_VERIFICATION}.get(decision)
        if not target:
            raise DomainError("decision must be approve, reject, archive or reopen")
        if meal.status == MealState.UNSAFE and target == MealState.APPROVED:
            raise DomainError("An UNSAFE meal can never be approved. Reject it or change the recipe.", status_code=409, code="unsafe_cannot_be_approved")
        if meal.status == MealState.WARNING and target == MealState.APPROVED and len(reason) < 5:
            raise DomainError("Write the clinical review note before approving a WARNING meal.", code="review_note_required")
        MealStateMachine(meal).transition(target, ctx_for(request.user, reason or decision))
        meal.refresh_from_db()
        write_audit(action=f"meal.{decision}", entity_type="meal", entity_id=meal.id, request=request, details={"reason": reason, "now": meal.status})
        return success_response({"id": str(meal.id), "status": meal.status})


class AdverseReactionListView(views.APIView):
    def get(self, request):
        qs = AdverseReactionReport.objects.select_related("patient", "meal", "reported_by").order_by("-created_at")[:100]
        return success_response([{
            "id": str(r.id), "patient": f"{r.patient.first_name} {r.patient.last_name}", "patient_id": str(r.patient_id), "meal": r.meal.name if r.meal else "",
            "description": r.description, "escalated": r.escalated, "reported_by": (r.reported_by.get_full_name() if r.reported_by else ""),
            "created_at": r.created_at.isoformat()} for r in qs])


class ReportsView(views.APIView):
    """Aggregates for the reports page: verdicts, top warning reasons, conflicts by category, plan and order states, intake."""

    def get(self, request):
        from apps.verification.models import VerificationFinding
        days = int(request.query_params.get("days", 30))
        since = timezone.now() - timedelta(days=days)
        runs = VerificationRun.objects.filter(created_at__gte=since)
        verdicts = Counter(runs.values_list("classification", flat=True))
        findings = VerificationFinding.objects.filter(run__created_at__gte=since)
        by_category = Counter(findings.values_list("conflict_category", flat=True))
        by_severity = Counter(findings.values_list("severity", flat=True))
        per_day = Counter(r.date().isoformat() for r in runs.values_list("created_at", flat=True))
        total = sum(verdicts.values()) or 1
        return success_response({
            "days": days,
            "runs": sum(verdicts.values()),
            "verdicts": {k or "FAILED": v for k, v in verdicts.items()},
            "warning_rate": round(100 * verdicts.get("WARNING", 0) / total, 1),
            "unsafe_rate": round(100 * verdicts.get("UNSAFE", 0) / total, 1),
            "findings_by_category": dict(by_category.most_common(12)),
            "findings_by_severity": dict(by_severity),
            "runs_per_day": dict(sorted(per_day.items())),
            "plans": dict(DietPlan.objects.values_list("status").annotate(n=Count("id"))),
            "orders": dict(MealOrder.objects.values_list("status").annotate(n=Count("id"))),
            "alerts": dict(ClinicalAlert.objects.values_list("alert_type").annotate(n=Count("id"))),
        })


class MealCrossContactView(views.APIView):
    """Record the cross-contact review of the current recipe version: either 'nothing to declare' or a list of declarations.
    Without this review the meal can never be SAFE (absence of information is not absence of risk). A change re-opens verification."""
    permission_classes = [RoleAccess]
    write_roles = CLINICIANS + ("kitchen",)

    def post(self, request, pk):
        from django.db import transaction
        from apps.ingredients.models import Ingredient
        from apps.meals.models import CrossContactDeclaration
        from apps.verification.services import invalidate_meal_verification
        meal = get_object_or_404(Meal, pk=pk)
        version = meal.versions.filter(is_current=True).first()
        if not version:
            raise DomainError("This meal has no current recipe version.")
        with transaction.atomic():
            for d in request.data.get("declarations", []) or []:
                ing = get_object_or_404(Ingredient, pk=d.get("allergen_ingredient"))
                CrossContactDeclaration.objects.create(meal_version=version, allergen_ingredient=ing, risk_level=d.get("risk_level", "possible"),
                                                       shared_equipment=bool(d.get("shared_equipment")), is_verified=bool(d.get("is_verified", True)),
                                                       declaration_text=d.get("declaration_text", ""))
            version.cross_contact_reviewed = True
            version.cross_contact_reviewed_by = request.user
            version.cross_contact_reviewed_at = timezone.now()
            version.save(update_fields=["cross_contact_reviewed", "cross_contact_reviewed_by", "cross_contact_reviewed_at", "updated_at"])
            invalidate_meal_verification(meal)
        write_audit(action="meal.cross_contact_review", entity_type="meal", entity_id=meal.id, request=request,
                    details={"declarations": len(request.data.get("declarations", []) or [])})
        meal.refresh_from_db()
        return success_response({"id": str(meal.id), "status": meal.status, "cross_contact_reviewed": True})
