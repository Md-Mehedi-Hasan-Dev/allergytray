"""Diet plan generation, review, re-verification and approval.

  * candidate meals are screened per patient by the verification engine; UNSAFE never enters the optimiser, WARNING only if the dietitian allows it;
  * a patient with an unacknowledged possible-adverse-reaction alert gets NO automated plan (clinical escalation instead);
  * APPROVAL RE-VERIFIES every meal against the patient's profile as it is at that moment, blocks on UNSAFE/FAILED, requires acknowledgement of WARNING meals;
  * any change to a patient's clinical profile re-verifies their live plans and suspends one that became unsafe.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any, Dict, List, Optional

from django.db import transaction
from django.utils import timezone

from apps.accounts.exceptions import DomainError
from apps.accounts.utils import ctx_for
from apps.common.state_machine import TransitionContext
from apps.diet_planning.models import DietPlan, DietPlanApproval, DietPlanMeal, DietPlanRevision, DietPlanState, DietPlanVersion
from apps.diet_planning.optimizer import Candidate, NutrientGoal, extract_bounds, plan_days
from apps.diet_planning.state_machines import DietPlanStateMachine
from apps.meals.models import Meal, MealState
from apps.patients.models import Patient
from apps.therapeutic_diets.models import PatientTherapeuticDiet
from apps.verification.services import current_version, profile_fingerprint, run_meal_verification, screen_meal

SLOT_ORDER = ["breakfast", "morning_snack", "lunch", "afternoon_snack", "dinner", "night_snack"]
DEFAULT_SLOTS = ["breakfast", "morning_snack", "lunch", "afternoon_snack", "dinner"]
DEFAULT_PORTIONS = [1.0, 1.5]
LIVE_STATES = [DietPlanState.DIETITIAN_REVIEW, DietPlanState.SUBMITTED_FOR_DOCTOR, DietPlanState.DOCTOR_REVIEW, DietPlanState.APPROVED, DietPlanState.ACTIVE]
EXCLUDED_MEAL_STATES = {MealState.REJECTED, MealState.ARCHIVED, MealState.DRAFT, MealState.INGREDIENTS_INCOMPLETE}
SYSTEM = TransitionContext(actor_id=None, actor_role="system", actor_roles=("system",), reason="")


def _norm(s) -> str:
    return " ".join(str(s or "").casefold().split())


def open_reaction_alert(patient):
    from apps.tracking.models import ClinicalAlert
    return ClinicalAlert.objects.filter(patient=patient, alert_type="adverse_reaction", is_acknowledged=False).first()


def assert_no_open_reaction(patient) -> None:
    if open_reaction_alert(patient):
        raise DomainError("A possible adverse reaction is open for this patient. Automated recommendations are paused until a clinician reviews and closes the alert.",
                          code="clinical_escalation_open", status_code=409)


def goals_for(patient: Patient) -> Dict[str, Any]:
    """Daily nutrition goals. Approved targets and diet constraints become HARD limits; unapproved targets are soft."""
    hard: Dict[str, List[Optional[float]]] = {}
    soft: Dict[str, float] = {}
    notes: List[str] = []

    def tighten(code, lo, hi):
        cur = hard.setdefault(code, [None, None])
        if lo is not None:
            cur[0] = lo if cur[0] is None else max(cur[0], lo)
        if hi is not None:
            cur[1] = hi if cur[1] is None else min(cur[1], hi)

    for t in patient.nutrition_targets.filter(is_active=True, period="daily"):
        lo = float(t.min_value) if t.min_value is not None else None
        hi = float(t.max_value) if t.max_value is not None else None
        if t.approved_by_id:
            tighten(t.nutrient_code, lo, hi)
        elif lo is not None or hi is not None:
            notes.append(f"{t.nutrient_code} limits are not clinician-approved, so they are used as goals only.")
        goal = float(t.target_value) if t.target_value is not None else (lo + hi) / 2 if lo is not None and hi is not None else None
        if goal:
            soft[t.nutrient_code] = goal
    for a in PatientTherapeuticDiet.objects.filter(patient=patient, is_active=True).select_related("diet"):
        for c in a.diet.constraints.filter(is_active=True, scope__in=["daily", "per_day"]):
            for code, (lo, hi) in extract_bounds(c.expression).items():
                tighten(code, lo, hi)
    codes = set(hard) | set(soft) | {"energy_kcal", "protein_g"}
    goals = [NutrientGoal(code=c, target=soft.get(c), min=hard.get(c, [None, None])[0], max=hard.get(c, [None, None])[1]) for c in sorted(codes)]
    return {"goals": goals, "notes": notes, "codes": sorted(codes)}


def _preference_score(patient: Patient, meal: Meal, ingredient_names: List[str]) -> float:
    names = [_norm(meal.name)] + [_norm(n) for n in ingredient_names]
    score = 0.0
    for p in patient.preferences.filter(is_active=True, preference_type__in=["like", "dislike"]):
        key = _norm(p.key)
        if key and any(key in n for n in names):
            score += float(p.weight) * (1 if p.preference_type == "like" else -1)
    return max(-1.0, min(1.0, score))


def _hard_excluded(patient: Patient, ingredient_names: List[str]) -> Optional[str]:
    """Religious/cultural dietary rules are honoured as hard exclusions, not preferences."""
    for p in patient.preferences.filter(is_active=True, preference_type__in=["religious", "cultural"]):
        key = _norm(p.key)
        if key and any(key in _norm(n) for n in ingredient_names):
            return p.key
    return None


def build_candidates(patient: Patient, slots: List[str], codes: List[str], portions: Optional[List[float]] = None) -> List[Candidate]:
    portions = portions or DEFAULT_PORTIONS
    out: List[Candidate] = []
    for meal in Meal.objects.filter(is_active=True, is_available=True, category__in=slots).exclude(status__in=EXCLUDED_MEAL_STATES):
        version = current_version(meal)
        if not version or not hasattr(version, "recipe"):
            continue
        names = [ri.ingredient.canonical_name for ri in version.recipe.ingredients.select_related("ingredient")]
        if not names or _hard_excluded(patient, names):
            continue
        report = screen_meal(patient=patient, meal=meal)
        cls = report.get("classification")
        if cls not in {"SAFE", "WARNING"}:
            continue
        nutr = (report.get("_nutrition") or {}).get("nutrients", {})
        for p in portions:
            out.append(Candidate(meal_id=str(meal.id), name=meal.name if p == 1.0 else f"{meal.name} (x{p:g})", slot=meal.category, classification=cls,
                                 nutrients={c: (None if (nutr.get(c) or {}).get("value") is None else (nutr[c]["value"] * p)) for c in codes},
                                 preference=_preference_score(patient, meal, names), portion=p))
    return out


@transaction.atomic
def generate_diet_plan(plan: DietPlan, actor, *, slots: Optional[List[str]] = None, allow_warning: bool = False, portions: Optional[List[float]] = None) -> DietPlan:
    patient = plan.patient
    assert_no_open_reaction(patient)
    slots = [s for s in SLOT_ORDER if s in (slots or DEFAULT_SLOTS)] or DEFAULT_SLOTS
    ctx = ctx_for(actor, "generate")
    if plan.status != DietPlanState.DRAFT:
        DietPlanStateMachine(plan).transition(DietPlanState.DRAFT, ctx_for(actor, "regenerate"))
    DietPlanStateMachine(plan).transition(DietPlanState.GENERATING, ctx)
    g = goals_for(patient)
    days = min(14, (plan.end_date - plan.start_date).days + 1) if plan.plan_type != "daily" else 1
    candidates = build_candidates(patient, slots, g["codes"], portions)
    result = plan_days(candidates, slots, days, g["goals"], allow_warning=allow_warning)
    number = (plan.versions.order_by("-version_number").values_list("version_number", flat=True).first() or 0) + 1
    plan.versions.update(is_current=False)
    version = DietPlanVersion.objects.create(
        diet_plan=plan, version_number=number, is_current=True, profile_fingerprint=profile_fingerprint(patient),
        snapshot={"generated_at": timezone.now().isoformat(), "solver": result.solver, "status": result.status, "objective": result.objective,
                  "explanation": result.explanation, "diagnostics": result.diagnostics, "goal_notes": g["notes"], "slots": slots, "allow_warning": allow_warning,
                  "hard_limits": {x.code: {"min": x.min, "max": x.max} for x in g["goals"] if x.min is not None or x.max is not None}},
        nutrition_totals={str(d["day"]): d["totals"] for d in result.days})
    plan.current_version_number = number
    if result.status not in {"OPTIMAL", "FEASIBLE"}:
        DietPlanStateMachine(plan).transition(DietPlanState.DRAFT, SYSTEM)
        DietPlanRevision.objects.create(diet_plan=plan, summary=f"Generation produced no plan ({result.status})", changed_by=actor,
                                        details={"explanation": result.explanation, "diagnostics": result.diagnostics})
        plan.current_version_number = number
        plan.save(update_fields=["current_version_number", "updated_at"])
        return plan
    meal_by_id = {str(m.id): m for m in Meal.objects.filter(id__in={v["meal_id"] for d in result.days for v in d["slots"].values()})}
    for d in result.days:
        for slot, v in d["slots"].items():
            meal = meal_by_id[v["meal_id"]]
            run = run_meal_verification(patient=patient, meal=meal, requested_by=actor, purpose="diet_plan")
            if run.classification not in {"SAFE", "WARNING"}:
                raise DomainError(f"'{meal.name}' was {run.classification} when re-checked; generation stopped.", code="verification_changed", status_code=409)
            DietPlanMeal.objects.create(
                diet_plan_version=version, meal=meal, meal_version=run.request.meal_version, service_date=plan.start_date + timedelta(days=d["day"]),
                meal_category=slot, portion_multiplier=v.get("portion", 1.0), verification_classification=run.classification, verification_run=run,
                notes="Auto-generated recommendation. Not an approval." + (" WARNING meal: needs clinical review." if run.classification == "WARNING" else ""))
    plan.save(update_fields=["current_version_number", "updated_at"])
    DietPlanStateMachine(plan).transition(DietPlanState.GENERATED, ctx)
    DietPlanStateMachine(plan).transition(DietPlanState.DIETITIAN_REVIEW, ctx)
    DietPlanRevision.objects.create(diet_plan=plan, summary=f"Generated version {number} ({result.solver}, {result.status})", changed_by=actor, details={"explanation": result.explanation})
    return plan


@transaction.atomic
def replace_plan_meal(plan: DietPlan, row_id, new_meal: Meal, actor, notes: str = "") -> DietPlanMeal:
    """Dietitian swaps one meal. The new meal is verified for this patient first; UNSAFE/FAILED are refused."""
    if plan.status not in {DietPlanState.DIETITIAN_REVIEW, DietPlanState.MODIFICATION_REQUIRED, DietPlanState.DRAFT}:
        raise DomainError(f"A plan in state {plan.status} cannot be edited.", status_code=409, code="invalid_state")
    version = plan.versions.filter(is_current=True).first()
    row = version.meals.select_related("meal").get(pk=row_id)
    run = run_meal_verification(patient=plan.patient, meal=new_meal, requested_by=actor, purpose="diet_plan")
    if run.classification in {"UNSAFE", "FAILED"}:
        raise DomainError(f"'{new_meal.name}' is {run.classification} for this patient and cannot be added. {run.headline}", code="unsafe_meal", status_code=409)
    if run.classification == "WARNING" and not notes.strip():
        raise DomainError(f"'{new_meal.name}' is a WARNING meal for this patient. Add a note explaining the clinical review before using it.", code="warning_needs_note", status_code=409)
    old = row.meal.name
    row.meal, row.meal_version = new_meal, run.request.meal_version
    row.verification_classification, row.verification_run, row.notes = run.classification, run, notes or "Replaced by dietitian"
    row.save()
    DietPlanRevision.objects.create(diet_plan=plan, summary=f"{row.service_date} {row.meal_category}: {old} -> {new_meal.name}", changed_by=actor,
                                    details={"classification": run.classification, "notes": notes})
    version.profile_fingerprint = profile_fingerprint(plan.patient)
    version.save(update_fields=["profile_fingerprint", "updated_at"])
    return row


def verify_plan_meals(plan: DietPlan, *, persist: bool = False, actor=None) -> Dict[str, Any]:
    """Re-check every meal of the current plan version against the patient's CURRENT profile."""
    version = plan.versions.filter(is_current=True).first()
    results, worst = [], "SAFE"
    rank = {"SAFE": 0, "WARNING": 1, "UNSAFE": 2, "FAILED": 3}
    for row in (version.meals.select_related("meal") if version else []):
        if persist:
            run = run_meal_verification(patient=plan.patient, meal=row.meal, requested_by=actor, purpose="diet_plan_approval")
            row.verification_classification, row.verification_run, row.meal_version = run.classification, run, run.request.meal_version
            row.save(update_fields=["verification_classification", "verification_run", "meal_version", "updated_at"])
            cls, headline = run.classification, run.headline
        else:
            rep = screen_meal(patient=plan.patient, meal=row.meal)
            cls, headline = rep.get("classification", "FAILED"), rep.get("headline", "")
        worst = cls if rank.get(cls, 3) > rank[worst] else worst
        results.append({"row_id": str(row.id), "date": row.service_date.isoformat(), "slot": row.meal_category, "meal": row.meal.name, "classification": cls, "headline": headline})
    return {"worst": worst, "meals": results, "unsafe": [r for r in results if r["classification"] in {"UNSAFE", "FAILED"}],
            "warnings": [r for r in results if r["classification"] == "WARNING"]}


def plan_is_stale(plan: DietPlan) -> bool:
    v = plan.versions.filter(is_current=True).first()
    return bool(v and v.profile_fingerprint and v.profile_fingerprint != profile_fingerprint(plan.patient))


def _alert(patient, message: str, **meta):
    from apps.tracking.models import ClinicalAlert
    ClinicalAlert.objects.create(patient=patient, alert_type="plan_reverification", severity="critical", message=message, metadata=meta)


def reverify_live_plans(patient: Patient, *, request=None, reason: str = "") -> Dict[str, Any]:
    """Called after ANY change to the patient's clinical profile (spec rule 14)."""
    suspended, returned, stale = [], [], []
    for plan in list(DietPlan.objects.filter(patient=patient, status__in=LIVE_STATES)):
        check = verify_plan_meals(plan)
        if check["worst"] in {"UNSAFE", "FAILED"}:
            names = ", ".join(sorted({m["meal"] for m in check["unsafe"]}))
            msg = f"Plan '{plan.title}' contains meals that are no longer safe after: {reason}. Affected: {names}."
            try:
                sm = DietPlanStateMachine(plan)
                if plan.status == DietPlanState.ACTIVE:
                    sm.transition(DietPlanState.SUSPENDED, SYSTEM); suspended.append(plan.title)
                elif plan.status == DietPlanState.DOCTOR_REVIEW:
                    sm.transition(DietPlanState.MODIFICATION_REQUIRED, SYSTEM); returned.append(plan.title)
                elif plan.status == DietPlanState.DIETITIAN_REVIEW:
                    sm.transition(DietPlanState.DRAFT, SYSTEM); returned.append(plan.title)
                elif plan.status == DietPlanState.SUBMITTED_FOR_DOCTOR:
                    sm.transition(DietPlanState.DIETITIAN_REVIEW, SYSTEM); returned.append(plan.title)
                elif plan.status == DietPlanState.APPROVED:
                    sm.transition(DietPlanState.ACTIVE, SYSTEM); sm.transition(DietPlanState.SUSPENDED, SYSTEM); suspended.append(plan.title)
            finally:
                _alert(patient, msg, plan_id=str(plan.id), reason=reason)
        elif plan_is_stale(plan):
            stale.append(plan.title)
    parts = []
    if suspended:
        parts.append(f"Suspended: {', '.join(suspended)}")
    if returned:
        parts.append(f"Sent back for changes: {', '.join(returned)}")
    if stale:
        parts.append(f"Needs re-verification before approval: {', '.join(stale)}")
    return {"plans_checked": len(LIVE_STATES) and DietPlan.objects.filter(patient=patient, status__in=LIVE_STATES).count(), "suspended": suspended, "returned": returned,
            "stale": stale, "message": "; ".join(parts) if parts else "ok"}


@transaction.atomic
def approve_plan(plan: DietPlan, physician, *, notes: str = "", acknowledge_warnings: bool = False) -> DietPlan:
    """Physician approval with a fresh verification at the moment of decision."""
    if plan.status not in {DietPlanState.SUBMITTED_FOR_DOCTOR, DietPlanState.DOCTOR_REVIEW}:
        raise DomainError(f"A plan in state {plan.status} cannot be approved.", status_code=409, code="invalid_state")
    ctx = ctx_for(physician, notes or "approved")
    if plan.status == DietPlanState.SUBMITTED_FOR_DOCTOR:
        DietPlanStateMachine(plan).transition(DietPlanState.DOCTOR_REVIEW, ctx)
    check = verify_plan_meals(plan, persist=True, actor=physician)
    if check["unsafe"]:
        raise DomainError("Approval blocked: meals in this plan are no longer safe for this patient.", code="unsafe_on_approval", status_code=409, details={"meals": check["unsafe"]})
    if check["warnings"] and not acknowledge_warnings:
        raise DomainError("This plan contains WARNING meals. Review them and approve again with acknowledge_warnings=true and a note.",
                          code="warnings_need_acknowledgement", status_code=409, details={"meals": check["warnings"]})
    if check["warnings"] and not notes.strip():
        raise DomainError("A note is required when approving a plan that contains WARNING meals.", code="warning_needs_note", status_code=409)
    version = plan.versions.filter(is_current=True).first()
    version.profile_fingerprint = profile_fingerprint(plan.patient)
    version.save(update_fields=["profile_fingerprint", "updated_at"])
    DietPlanStateMachine(plan).transition(DietPlanState.APPROVED, ctx)
    DietPlanApproval.objects.create(diet_plan=plan, decision="approved", decided_by=physician, notes=notes, patient_profile_version=plan.patient.record_version,
                                    plan_version_number=plan.current_version_number)
    DietPlanStateMachine(plan).transition(DietPlanState.ACTIVE, ctx_for(physician, "activate approved plan"))
    return plan


def expire_due_plans() -> int:
    n = 0
    for plan in DietPlan.objects.filter(status=DietPlanState.ACTIVE, end_date__lt=timezone.localdate()):
        DietPlanStateMachine(plan).transition(DietPlanState.EXPIRED, SYSTEM)
        n += 1
    return n
