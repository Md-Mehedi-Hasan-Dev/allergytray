"""Build engine payloads from the database and persist verification runs.

  * the FULL reachable relationship graph is loaded (every hop, breadth-first, depth-limited), plus taxonomy links from `parent_ingredient`
    (child is_a parent), so allergens hidden behind several layers of derived ingredients are visible to the engine;
  * the patient's own clinical profile is sent (allergies, restrictions, condition rules, diet constraints, targets + whether each target is approved);
  * every run stores a hash of the exact engine input + engine version, so it can be reproduced and a changed profile / recipe /
    relationship can be detected as "stale".
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, Iterable, List, Optional

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.allergies.models import PatientAllergy
from apps.clinical_rules.models import MedicalConditionRule
from apps.ingredients.models import Ingredient, IngredientAllergenComponent, IngredientRelationship
from apps.meals.models import Meal
from apps.nutrition.calculations import calculate_meal_nutrition, required_nutrient_codes
from apps.patients.models import Patient
from apps.therapeutic_diets.models import PatientTherapeuticDiet
from apps.verification.client import VerificationServiceError, call_verification_service
from apps.verification.models import (
    SafetyClassification, VerificationFinding, VerificationRequest, VerificationRuleTrace, VerificationRun, VerificationRunState, VerificationStageResult,
)

TAXONOMY_TYPE = "is_a"


def load_graph(start_ids: Iterable, max_depth: Optional[int] = None) -> Dict[str, Any]:
    """Breadth-first load of every relationship reachable from `start_ids` (all hops)."""
    max_depth = max_depth or getattr(settings, "INGREDIENT_GRAPH_MAX_DEPTH", 12)
    seen: set = set()
    frontier = {str(i) for i in start_ids if i}
    relationships: List[Dict[str, Any]] = []
    components: List[Dict[str, Any]] = []
    names: Dict[str, str] = {}
    edge_keys: set = set()
    for _ in range(max_depth + 1):
        frontier -= seen
        if not frontier:
            break
        seen |= frontier
        nxt: set = set()
        for ing in Ingredient.objects.filter(id__in=frontier).values("id", "canonical_name", "parent_ingredient_id", "verification_status"):
            sid = str(ing["id"])
            names[sid] = ing["canonical_name"]
            if ing["parent_ingredient_id"]:
                pid = str(ing["parent_ingredient_id"])
                key = (sid, pid, TAXONOMY_TYPE)
                if key not in edge_keys:
                    edge_keys.add(key)
                    ok = ing["verification_status"] == "verified"
                    relationships.append({"source_ingredient_id": sid, "target_ingredient_id": pid, "relationship_type": TAXONOMY_TYPE,
                                          "is_clinically_validated": ok, "creates_definitive_allergy_conflict": ok, "provenance": "ingredient taxonomy (parent_ingredient)"})
                nxt.add(pid)
        for rel in IngredientRelationship.objects.filter(source_ingredient_id__in=frontier, is_active=True):
            key = (str(rel.source_ingredient_id), str(rel.target_ingredient_id), rel.relationship_type)
            if key in edge_keys:
                continue
            edge_keys.add(key)
            relationships.append({"id": str(rel.id), "source_ingredient_id": key[0], "target_ingredient_id": key[1], "relationship_type": rel.relationship_type,
                                  "is_clinically_validated": rel.is_clinically_validated,
                                  "creates_definitive_allergy_conflict": rel.creates_definitive_allergy_conflict, "provenance": rel.provenance})
            nxt.add(key[1])
        for ac in IngredientAllergenComponent.objects.filter(ingredient_id__in=frontier):
            key = (str(ac.ingredient_id), str(ac.allergen_ingredient_id), "component")
            if key in edge_keys:
                continue
            edge_keys.add(key)
            components.append({"ingredient_id": key[0], "allergen_ingredient_id": key[1], "is_confirmed": ac.is_confirmed})
            nxt.add(key[1])
        frontier = nxt
    missing = [i for i in seen if i not in names]
    if missing:
        for ing in Ingredient.objects.filter(id__in=missing).values("id", "canonical_name"):
            names[str(ing["id"])] = ing["canonical_name"]
    # stable order => stable input hash (database row order is not guaranteed)
    relationships.sort(key=lambda r: (r["source_ingredient_id"], r["target_ingredient_id"], r["relationship_type"]))
    components.sort(key=lambda c: (c["ingredient_id"], c["allergen_ingredient_id"]))
    return {"relationships": relationships, "components": components, "names": names}


def patient_profile_payload(patient: Patient) -> Dict[str, Any]:
    allergies = [{"allergy_id": str(a.id), "ingredient_id": str(a.ingredient_id) if a.ingredient_id else None, "normalized_identity": a.normalized_identity,
                  "original_recorded_name": a.original_recorded_name, "severity": a.severity, "verification_status": a.verification_status, "is_active": a.is_active}
                 for a in PatientAllergy.objects.filter(patient=patient, is_active=True).order_by("id")]
    constraints = []
    for assignment in PatientTherapeuticDiet.objects.filter(patient=patient, is_active=True).select_related("diet").order_by("id"):
        for c in assignment.diet.constraints.filter(is_active=True).order_by("id"):
            constraints.append({"constraint_id": str(c.id), "name": c.name, "scope": c.scope, "severity": c.severity, "expression": c.expression, "diet_code": assignment.diet.code})
    rules = {r.condition_code: r for r in MedicalConditionRule.objects.filter(is_active=True)}
    conditions = []
    for m in patient.medical_conditions.filter(is_active=True).order_by("id"):
        rule = rules.get(m.condition_code) if m.condition_code else None
        conditions.append({"id": str(m.id), "condition_code": m.condition_code, "condition_name": m.condition_name, "severity": m.severity,
                           "rule_expression": rule.expression if rule else None, "rule_severity": rule.severity if rule else None})
    restrictions = [{"id": str(r.id), "restriction_type": r.restriction_type, "target_key": r.target_key, "operator": r.operator, "value": r.value,
                     "is_critical": r.is_critical, "is_active": r.is_active, "expression": (r.value or {}).get("expression") if isinstance(r.value, dict) else None}
                    for r in patient.dietary_restrictions.filter(is_active=True).order_by("id")]
    targets = [{"nutrient_code": t.nutrient_code, "min_value": float(t.min_value) if t.min_value is not None else None,
                "max_value": float(t.max_value) if t.max_value is not None else None, "target_value": float(t.target_value) if t.target_value is not None else None,
                "unit": t.unit, "period": t.period, "is_approved": t.approved_by_id is not None}
               for t in patient.nutrition_targets.filter(is_active=True).order_by("nutrient_code", "period")]
    profile_complete = bool(patient.allergy_documentation_status not in {"unknown", "incomplete"} and patient.weight_kg and patient.height_cm)
    return {"patient_id": str(patient.id), "allergy_documentation_status": patient.allergy_documentation_status, "allergies": allergies,
            "medical_conditions": conditions, "dietary_restrictions": restrictions, "therapeutic_constraints": constraints, "nutrition_targets": targets,
            "profile_complete": profile_complete, "allergy_profile_verified": patient.allergy_profile_state == "VERIFIED"}


def profile_fingerprint(patient: Patient) -> str:
    """Hash of everything about the patient that can change a verdict. Used to detect stale verifications."""
    return hashlib.sha256(json.dumps(patient_profile_payload(patient), sort_keys=True, default=str).encode()).hexdigest()


class _SubRI:
    """A recipe line with an ingredient transiently replaced (verify a substitution before it happens)."""

    def __init__(self, ri, substitute: Ingredient) -> None:
        self.ingredient, self.ingredient_id = substitute, substitute.id
        self.quantity, self.unit = ri.quantity, ri.unit


def recipe_lines(meal_version, substitutions: Optional[Dict[str, Ingredient]] = None) -> list:
    recipe = getattr(meal_version, "recipe", None)
    if not recipe:
        return []
    out = []
    for ri in recipe.ingredients.select_related("ingredient"):
        sub = (substitutions or {}).get(str(ri.ingredient_id))
        out.append(_SubRI(ri, sub) if sub else ri)
    return out


def build_payload(patient: Patient, meal: Meal, meal_version, substitutions: Optional[Dict[str, Ingredient]] = None) -> dict:
    lines = recipe_lines(meal_version, substitutions)
    profile = patient_profile_payload(patient)
    ingredients = [{"ingredient_id": str(li.ingredient_id), "name": li.ingredient.canonical_name, "category": li.ingredient.category,
                    "quantity": float(li.quantity), "unit": li.unit, "verification_status": li.ingredient.verification_status,
                    "composition_verified": li.ingredient.verification_status == "verified" and li.ingredient.allergen_info_status != "unknown"} for li in lines]
    declarations = list(meal_version.cross_contact_declarations.order_by("allergen_ingredient_id", "id"))
    start_ids = [i["ingredient_id"] for i in ingredients] + [a["ingredient_id"] for a in profile["allergies"] if a["ingredient_id"]]
    start_ids += [str(d.allergen_ingredient_id) for d in declarations]
    graph = load_graph(start_ids)
    constraints = [type("C", (), {"expression": c["expression"]}) for c in profile["therapeutic_constraints"]]
    required = required_nutrient_codes(targets=patient.nutrition_targets.filter(is_active=True), constraints=constraints,
                                       restrictions=patient.dietary_restrictions.filter(is_active=True))
    nutrition = calculate_meal_nutrition(lines, required=required) if lines else {"overall_status": "UNKNOWN", "nutrients": {}}
    return {"patient": profile,
            "meal": {"meal_id": str(meal.id), "meal_version_id": str(meal_version.id), "name": meal.name, "category": meal.category,
                     "texture": (meal.metadata or {}).get("texture"), "ingredients": ingredients,
                     "cross_contact": [{"allergen_ingredient_id": str(d.allergen_ingredient_id), "risk_level": d.risk_level, "shared_equipment": d.shared_equipment,
                                        "is_verified": d.is_verified, "declaration_text": d.declaration_text} for d in declarations],
                     "cross_contact_reviewed": bool(meal_version.cross_contact_reviewed), "nutrition": nutrition,
                     "relationship_graph": graph["relationships"], "allergen_components": graph["components"], "ingredient_names": graph["names"]},
            "max_graph_depth": getattr(settings, "INGREDIENT_GRAPH_MAX_DEPTH", 12)}


def current_version(meal: Meal):
    return meal.versions.filter(is_current=True).select_related("recipe").first()


def screen_meal(*, patient: Patient, meal: Meal, substitutions: Optional[Dict[str, Ingredient]] = None) -> Dict[str, Any]:
    """Run the engine WITHOUT writing anything (used to screen many candidate meals quickly)."""
    version = current_version(meal)
    if not version:
        return {"classification": "FAILED", "headline": "Meal has no current version", "findings": [], "mandatory_checks": []}
    try:
        payload = build_payload(patient, meal, version, substitutions)
        report = call_verification_service(payload)
        report["_nutrition"] = payload["meal"]["nutrition"]       # lets callers (planner, recommender) reuse it
        return report
    except VerificationServiceError as exc:
        return {"classification": "FAILED", "headline": f"Technical failure: {exc}", "findings": [], "mandatory_checks": [], "error": str(exc)}


@transaction.atomic
def run_meal_verification(*, patient: Patient, meal: Meal, requested_by=None, substitutions: Optional[Dict[str, Ingredient]] = None,
                          purpose: str = "meal_safety") -> VerificationRun:
    """Verify a meal for a patient and persist the complete, reproducible record."""
    version = current_version(meal)
    if not version:
        raise ValueError("Meal has no current version")
    request = VerificationRequest.objects.create(patient=patient, meal=meal, meal_version=version, requested_by=requested_by, purpose=purpose, status="running")
    run = VerificationRun.objects.create(request=request, status=VerificationRunState.PENDING, started_at=timezone.now())
    payload = build_payload(patient, meal, version, substitutions)
    payload["request_id"] = str(request.id)
    try:
        report = call_verification_service(payload)
    except VerificationServiceError as exc:
        run.status, run.classification, run.error_message = VerificationRunState.FAILED, SafetyClassification.FAILED, str(exc)
        run.explanation = "Verification technical failure. Technical failure is never classified as SAFE."
        run.completed_at = timezone.now()
        run.save()
        request.status = "failed"
        request.save(update_fields=["status"])
        return run
    run.classification = report.get("classification", SafetyClassification.FAILED)
    run.explanation, run.report = report.get("explanation", ""), report
    run.headline = (report.get("headline") or "")[:500]
    run.input_hash, run.engine_version = report.get("input_hash", ""), report.get("engine_version", "")
    run.status = (VerificationRunState.REQUIRES_REVIEW if run.classification == SafetyClassification.WARNING
                  else VerificationRunState.FAILED if run.classification == SafetyClassification.FAILED else VerificationRunState.COMPLETED)
    run.completed_at = timezone.now()
    run.save()
    for st in report.get("stage_results", []):
        VerificationStageResult.objects.create(run=run, stage=st.get("stage", ""), status=st.get("status", ""), details=st.get("details") or {})
    for f in report.get("findings", []):
        VerificationFinding.objects.create(run=run, patient_id=f.get("patient_id"), meal_id=f.get("meal_id"), ingredient_id=f.get("ingredient_id"),
                                           allergy_id=f.get("allergy_id"), conflict_category=f.get("conflict_category", ""), severity=f.get("severity", ""),
                                           matching_method=f.get("matching_method", ""), evidence_source=f.get("evidence_source", ""), rule_id=f.get("rule_id", ""),
                                           explanation=f.get("explanation", ""), metadata=f.get("metadata") or {})
    for t in report.get("rule_traces", []):
        VerificationRuleTrace.objects.create(run=run, rule_id=str(t.get("rule_id", "")), rule_name=str(t.get("rule_name", "")), passed=t.get("passed"), details=t.get("details") or {})
    request.status = "completed"
    request.save(update_fields=["status"])
    sync_meal_state(meal, run.classification)
    return run


def is_stale(run: VerificationRun) -> bool:
    """True when the patient, recipe, graph or engine changed since this run (its input hash no longer matches)."""
    req = run.request
    version = req.meal_version
    if not version.is_current or version.verification_invalidated:
        return True
    try:
        fresh = call_verification_service(build_payload(req.patient, req.meal, version))
    except VerificationServiceError:
        return True
    return fresh.get("input_hash") != run.input_hash


def invalidate_meal_verification(meal: Meal) -> None:
    """A material recipe change invalidates earlier verification (spec rule 13)."""
    from apps.meals.models import MealState
    meal.versions.filter(is_current=True).update(verification_invalidated=True)
    if meal.status in {MealState.SAFE, MealState.WARNING, MealState.UNSAFE, MealState.APPROVED, MealState.VERIFYING}:
        meal.status = MealState.READY_FOR_VERIFICATION
        meal.save(update_fields=["status", "updated_at"])


def sync_meal_state(meal: Meal, classification: str) -> None:
    """Report Table 22: after a completed run the SYSTEM moves the meal VERIFYING -> SAFE / WARNING / UNSAFE. The meal state is the outcome of
    the MOST RECENT check (for whichever patient); every patient-specific decision (planning, alternatives, orders, approval) re-screens the meal
    for that patient and never trusts this label."""
    from apps.common.state_machine import TransitionContext
    from apps.meals.models import MealState
    from apps.meals.state_machines import MealStateMachine
    if classification not in {"SAFE", "WARNING", "UNSAFE"}:
        return                                   # FAILED never changes a meal to a verdict state
    system = TransitionContext(actor_id=None, actor_role="system", actor_roles=("system",), reason="verification completed")
    meal.refresh_from_db(fields=["status", "record_version"])
    sm = MealStateMachine(meal)
    if meal.status in {MealState.SAFE, MealState.WARNING, MealState.UNSAFE}:
        sm.transition(MealState.READY_FOR_VERIFICATION, system)
    if meal.status != MealState.READY_FOR_VERIFICATION:
        return                                   # draft / incomplete / rejected / archived / approved are left alone
    sm.transition(MealState.VERIFYING, system)
    sm.transition(getattr(MealState, classification), system)


def meal_rule_context(meal: Meal) -> dict:
    """The context a rule expression sees for a meal (used by the 'test this rule' tool)."""
    from verification_service.engine.graph import compute_exposure, edges_from_payload
    from verification_service.engine.ingredient_normalizer import normalize_text
    version = current_version(meal)
    lines = recipe_lines(version) if version else []
    ids = [str(li.ingredient_id) for li in lines]
    graph = load_graph(ids)
    exposure = compute_exposure(ids, edges_from_payload(graph["relationships"], graph["components"]), graph["names"])
    definitive = exposure.all_reachable_ids(ids, "definitive")
    possible = exposure.all_reachable_ids(ids, "possible") - definitive
    nutrition = calculate_meal_nutrition(lines, required=None) if lines else {"nutrients": {}}
    return {"ingredient_ids": ids, "ingredient_names": [normalize_text(li.ingredient.canonical_name) for li in lines],
            "reachable_names": sorted({normalize_text(exposure.name(i)) for i in definitive}),
            "possible_names": sorted({normalize_text(exposure.name(i)) for i in possible}),
            "nutrients": nutrition["nutrients"], "texture": (meal.metadata or {}).get("texture"), "category": meal.category}
