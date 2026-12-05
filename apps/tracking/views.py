from datetime import timedelta

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework import generics, serializers, status, views

from apps.accounts.exceptions import DomainError, success_response
from apps.accounts.permissions import CARE_TEAM, CLINICIANS, RoleAccess
from apps.accounts.utils import ctx_for
from apps.audit.services import write_audit
from apps.meal_operations.models import MealOrder, MealOrderState
from apps.meal_operations.state_machines import MealOrderStateMachine
from apps.meals.models import Meal
from apps.nutrition.calculations import calculate_meal_nutrition, required_nutrient_codes
from apps.patients.models import Patient
from apps.tracking.models import AdverseReactionReport, ClinicalAlert, MealConsumptionRecord
from apps.tracking.summary import summarize_day

IGNORED_SYMPTOM_TEXT = {"", "none", "no", "nil", "n/a", "na", "-"}
RECORD_ROLES = CARE_TEAM + ("kitchen",)


class ConsumptionSerializer(serializers.ModelSerializer):
    meal_name = serializers.CharField(source="meal.name", read_only=True)

    class Meta:
        model = MealConsumptionRecord
        fields = "__all__"
        read_only_fields = ("id", "nutrition_snapshot", "created_at", "updated_at")


class AlertSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()
    acknowledged_by_name = serializers.SerializerMethodField()

    class Meta:
        model = ClinicalAlert
        fields = "__all__"

    def get_patient_name(self, o):
        return f"{o.patient.first_name} {o.patient.last_name}"

    def get_acknowledged_by_name(self, o):
        return (o.acknowledged_by.get_full_name() or o.acknowledged_by.email) if o.acknowledged_by_id else ""


def _raise_alert(patient, alert_type, severity, message, **meta):
    # (JSON "contains" lookups are not available on SQLite, so compare in Python)
    dup = any(all((a.metadata or {}).get(k) == v for k, v in meta.items())
              for a in ClinicalAlert.objects.filter(patient=patient, alert_type=alert_type, is_acknowledged=False)) if meta else False
    if not dup:
        ClinicalAlert.objects.create(patient=patient, alert_type=alert_type, severity=severity, message=message, metadata=meta)


class ConsumptionCreateView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = RECORD_ROLES

    @transaction.atomic
    def post(self, request):
        d = request.data
        patient = get_object_or_404(Patient, pk=d.get("patient_id"))
        meal = get_object_or_404(Meal, pk=d.get("meal_id"))
        order = MealOrder.objects.filter(pk=d["meal_order"]).first() if d.get("meal_order") else None
        version = order.meal_version if order else meal.versions.filter(is_current=True).select_related("recipe").first()
        if version is None or not hasattr(version, "recipe"):
            raise DomainError("This meal has no recipe, so its nutrition cannot be recorded.")
        status_value = d.get("status", "consumed")
        if status_value not in {"consumed", "partial", "rejected", "skipped"}:
            raise DomainError("status must be consumed, partial, rejected or skipped")
        try:
            percent = float(d.get("consumption_percentage", 100 if status_value == "consumed" else 50 if status_value == "partial" else 0))
        except (TypeError, ValueError):
            raise DomainError("consumption_percentage must be a number")
        if not 0 <= percent <= 100:
            raise DomainError("consumption_percentage must be between 0 and 100")
        if status_value in {"rejected", "skipped"}:
            percent = 0.0
        recorded_at = parse_datetime(d["recorded_at"]) if d.get("recorded_at") else timezone.now()
        if recorded_at is None:
            raise DomainError("recorded_at is not a valid date-time")
        if timezone.is_naive(recorded_at):
            recorded_at = timezone.make_aware(recorded_at)
        required = required_nutrient_codes(targets=patient.nutrition_targets.filter(is_active=True))
        nutrition = calculate_meal_nutrition(version.recipe.ingredients.select_related("ingredient"), required=required)["nutrients"]
        symptoms = (d.get("reported_symptoms") or "").strip()
        rec = MealConsumptionRecord.objects.create(
            patient=patient, meal=meal, meal_version=version, meal_order=order, planned_quantity=d.get("planned_quantity"), delivered_quantity=d.get("delivered_quantity"),
            consumed_quantity=d.get("consumed_quantity"), consumption_percentage=percent, status=status_value, recorded_by=request.user, recorded_at=recorded_at,
            comments=d.get("comments", ""), reported_symptoms=symptoms, nutrition_snapshot=nutrition)
        if order and order.status == MealOrderState.DELIVERED:
            target = {"consumed": MealOrderState.CONSUMED, "partial": MealOrderState.PARTIALLY_CONSUMED}.get(status_value, MealOrderState.REJECTED)
            MealOrderStateMachine(order).transition(target, ctx_for(request.user, "consumption recorded"))
        summary = summarize_day(patient, timezone.localtime(recorded_at).date())
        for c in summary["targets"]:
            if c["state"] == "over":
                _raise_alert(patient, "nutrition_deviation", "warning",
                             f"{c['nutrient_code']} intake is at least {c['lower_bound']:g} {c['unit']}, above the prescribed maximum of {c['max']:g}.",
                             nutrient=c["nutrient_code"], date=summary["date"])
        recent = list(MealConsumptionRecord.objects.filter(patient=patient).order_by("-recorded_at")[:3])
        if len(recent) == 3 and all(r.status in {"rejected", "skipped"} or float(r.consumption_percentage) < 50 for r in recent):
            _raise_alert(patient, "low_intake", "warning", "Intake has been below half of the served meal at the last three recorded meals.", date=summary["date"])
        escalated = False
        if symptoms.casefold() not in IGNORED_SYMPTOM_TEXT:
            escalated = True
            AdverseReactionReport.objects.create(patient=patient, meal=meal, consumption=rec, description=symptoms, reported_by=request.user, escalated=True,
                                                 escalation_notes="Automatic escalation: reported symptoms need clinical review.")
            _raise_alert(patient, "adverse_reaction", "critical",
                         f"Possible adverse/allergic reaction after '{meal.name}': {symptoms}. Clinical review required; automated recommendations are paused.",
                         consumption_id=str(rec.id))
        write_audit(action="tracking.consumption", entity_type="consumption", entity_id=rec.id, request=request, details={"escalated": escalated})
        return success_response({**ConsumptionSerializer(rec).data, "escalated": escalated, "day_summary": summary}, status_code=status.HTTP_201_CREATED)


class PatientDailyTrackingView(views.APIView):
    def get(self, request, patient_id):
        patient = get_object_or_404(Patient, pk=patient_id)
        day = parse_date(request.query_params.get("date") or timezone.localdate().isoformat())
        if day is None:
            raise DomainError("date must be YYYY-MM-DD")
        return success_response(summarize_day(patient, day))


class PatientWeeklyTrackingView(views.APIView):
    def get(self, request, patient_id):
        patient = get_object_or_404(Patient, pk=patient_id)
        end = parse_date(request.query_params.get("end") or timezone.localdate().isoformat())
        if end is None:
            raise DomainError("end must be YYYY-MM-DD")
        days = [summarize_day(patient, end - timedelta(days=i)) for i in range(6, -1, -1)]
        return success_response({"start": days[0]["date"], "end": end.isoformat(), "days": days})


class AlertListView(generics.ListAPIView):
    serializer_class = AlertSerializer
    filterset_fields = ("patient", "alert_type", "severity", "is_acknowledged")

    def get_queryset(self):
        return ClinicalAlert.objects.select_related("patient", "acknowledged_by").order_by("is_acknowledged", "-created_at")


class AlertAcknowledgeView(views.APIView):
    permission_classes = [RoleAccess]
    write_roles = CARE_TEAM

    def post(self, request, pk):
        alert = get_object_or_404(ClinicalAlert, pk=pk)
        if alert.alert_type == "adverse_reaction" and not any(request.user.has_role(r) for r in CLINICIANS) and not request.user.is_superuser:
            raise DomainError("Only a physician or dietitian can close a possible adverse-reaction alert.", status_code=403, code="forbidden")
        alert.is_acknowledged, alert.acknowledged_by = True, request.user
        alert.metadata = {**(alert.metadata or {}), "note": request.data.get("note", ""), "acknowledged_at": timezone.now().isoformat()}
        alert.save()
        write_audit(action="alert.acknowledge", entity_type="clinical_alert", entity_id=alert.id, request=request)
        return success_response(AlertSerializer(alert).data)
