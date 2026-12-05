"""Verification pipeline orchestrator. Each stage is an independently testable function.
profile -> meal -> normalization -> composition/graph closure -> allergy -> cross-contact -> medical -> therapeutic diet -> nutrition ->
conflict resolution -> classification (SAFE gate) -> explanation -> report.  Any exception yields FAILED - never SAFE. The report records
the engine version and a hash of the exact input, so a verdict can be reproduced and later detected as stale."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List

from verification_service.engine.allergy_evaluator import evaluate_allergies
from verification_service.engine.classification_engine import build_mandatory_checks, classify
from verification_service.engine.composition_resolver import resolve_compositions
from verification_service.engine.conflict_resolver import resolve_conflicts
from verification_service.engine.cross_contact_evaluator import evaluate_cross_contact
from verification_service.engine.explanation_engine import generate_explanation, headline
from verification_service.engine.ingredient_normalizer import normalize_ingredients, normalize_text
from verification_service.engine.medical_condition_evaluator import evaluate_medical_conditions
from verification_service.engine.nutrition_evaluator import evaluate_nutrition
from verification_service.engine.therapeutic_diet_evaluator import evaluate_therapeutic_diets
from verification_service.schemas.verification import ENGINE_VERSION, Finding, StageResult, VerificationCheckRequest, VerificationReport


def input_hash(payload: VerificationCheckRequest) -> str:
    data = payload.model_dump(mode="json", exclude={"request_id"})
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class VerificationOrchestrator:
    def run(self, payload: VerificationCheckRequest) -> VerificationReport:
        checks: List[str] = []
        stages: List[StageResult] = []
        findings: List[Finding] = []
        additional: List[str] = []
        traces: List[Dict[str, Any]] = []
        digest = ""
        try:
            digest = input_hash(payload)
            p, m = payload.patient, payload.meal
            allergies = [a.model_dump() for a in p.allergies]
            checks.append("patient_profile_retrieval")
            stages.append(StageResult(stage="PROFILE_LOADING", status="ok", details={
                "patient_id": p.patient_id, "allergy_documentation_status": p.allergy_documentation_status, "profile_complete": p.profile_complete,
                "allergy_profile_verified": p.allergy_profile_verified, "active_allergies": len([a for a in allergies if a["is_active"]])}))
            checks.append("meal_and_recipe_retrieval")
            meal_ingredients = [i.model_dump() for i in m.ingredients]
            stages.append(StageResult(stage="MEAL_RETRIEVAL", status="ok", details={"meal_id": m.meal_id, "ingredient_count": len(meal_ingredients)}))
            checks.append("ingredient_normalization")
            norm = normalize_ingredients(meal_ingredients)
            stages.append(StageResult(stage="INGREDIENT_VALIDATION", status="review" if norm["review_required"] else "ok",
                                      details={"review_required": norm["review_required"]}))
            checks.append("ingredient_composition_resolution")
            extra_ids = [a["ingredient_id"] for a in allergies if a.get("ingredient_id")] + [c.allergen_ingredient_id for c in m.cross_contact]
            resolved = resolve_compositions(norm["ingredients"], m.relationship_graph, m.allergen_components, names=m.ingredient_names,
                                            extra_start_ids=extra_ids, max_depth=payload.max_graph_depth)
            exposure = resolved["exposure"]
            stages.append(StageResult(stage="COMPOSITION_RESOLUTION", status="ok", details={
                "incomplete": len(resolved["incomplete_compositions"]), "graph_cycles": len(resolved["cycles"]), "graph_truncated": resolved["truncated"]}))

            taxonomy_parents = {}
            for aid in {str(x) for x in extra_ids if x}:
                c = exposure.closures.get(aid)
                if c:
                    taxonomy_parents[aid] = {k for k, r in c.reach.items() if r.path and all(e.type == "is_a" for e in r.path)}

            checks.append("allergy_conflict_detection")
            ar = evaluate_allergies(patient_id=p.patient_id, meal_id=m.meal_id, allergy_documentation_status=p.allergy_documentation_status,
                                    allergies=allergies, profile_verified=p.allergy_profile_verified, resolved_compositions=resolved["resolved"],
                                    normalized_ingredients=norm["ingredients"], exposure=exposure, taxonomy_parents=taxonomy_parents)
            findings += ar["findings"]
            additional += ar["additional_information_required"]
            stages.append(StageResult(stage="ALLERGY_CHECK", status="ok", details={"finding_count": len(ar["findings"])}))

            checks.append("cross_contact_evaluation")
            xc = evaluate_cross_contact(patient_id=p.patient_id, meal_id=m.meal_id, allergies=allergies,
                                        cross_contact=[c.model_dump() for c in m.cross_contact], exposure=exposure, reviewed=m.cross_contact_reviewed)
            findings += xc["findings"]
            additional += xc["additional_information_required"]
            stages.append(StageResult(stage="CROSS_CONTACT", status="ok", details={"finding_count": len(xc["findings"])}))

            meal_ids = [i["matched_ingredient_id"] for i in norm["ingredients"] if i.get("matched_ingredient_id")]
            definitive = exposure.all_reachable_ids(meal_ids, "definitive")
            possible = exposure.all_reachable_ids(meal_ids, "possible") - definitive
            nutrition = m.nutrition or {}
            ctx = {"ingredient_ids": meal_ids, "ingredient_names": [normalize_text(i["original_input"]) for i in norm["ingredients"]],
                   "definitive_ids": sorted(definitive), "possible_ids": sorted(possible),
                   "definitive_names": sorted({normalize_text(exposure.name(i)) for i in definitive}),
                   "possible_names": sorted({normalize_text(exposure.name(i)) for i in possible}),
                   "reachable_names": sorted({normalize_text(exposure.name(i)) for i in definitive}),
                   "nutrients": nutrition.get("nutrients", {}), "texture": m.texture or nutrition.get("texture"), "category": m.category}

            checks.append("medical_condition_evaluation")
            med = evaluate_medical_conditions(patient_id=p.patient_id, meal_id=m.meal_id, medical_conditions=p.medical_conditions,
                                              dietary_restrictions=p.dietary_restrictions, meal_context=ctx)
            findings += med["findings"]; traces += med["rule_traces"]; additional += med.get("additional_information_required", [])
            stages.append(StageResult(stage="MEDICAL_RULE_CHECK", status="ok", details={"finding_count": len(med["findings"])}))

            checks.append("therapeutic_diet_evaluation")
            ther = evaluate_therapeutic_diets(patient_id=p.patient_id, meal_id=m.meal_id, constraints=[c.model_dump() for c in p.therapeutic_constraints],
                                              meal_context=ctx, ingredients=norm["ingredients"])
            findings += ther["findings"]; traces += ther["rule_traces"]; additional += ther.get("additional_information_required", [])
            stages.append(StageResult(stage="THERAPEUTIC_DIET_CHECK", status="ok", details={"finding_count": len(ther["findings"])}))

            checks.append("nutritional_evaluation")
            nut = evaluate_nutrition(patient_id=p.patient_id, meal_id=m.meal_id, nutrition=nutrition, targets=[t.model_dump() for t in p.nutrition_targets])
            findings += nut["findings"]; traces += nut.get("rule_traces", []); additional += nut["additional_information_required"]
            stages.append(StageResult(stage="NUTRITION_CHECK", status="ok", details={"finding_count": len(nut["findings"])}))

            checks.append("rule_conflict_resolution")
            ordered = resolve_conflicts(findings)
            stages.append(StageResult(stage="CONFLICT_RESOLUTION", status="ok"))
            checks.append("safety_classification")
            gate = build_mandatory_checks(ordered, profile_complete=p.profile_complete, allergy_documentation_status=p.allergy_documentation_status)
            classification = classify(ordered, profile_complete=p.profile_complete, allergy_documentation_status=p.allergy_documentation_status, checks=gate)
            # Defensive invariants: these can never be violated, whatever a future edit does.
            if any(f.severity == "critical" for f in ordered):
                classification = "UNSAFE"
            if classification == "SAFE" and (any(f.severity in {"critical", "warning"} for f in ordered) or not all(c.passed for c in gate)):
                classification = "WARNING"
            todo = list(dict.fromkeys(additional))
            text = generate_explanation(classification=classification, findings=ordered, stage_results=stages, checks_performed=checks,
                                        additional_information_required=todo, mandatory_checks=gate)
            stages.append(StageResult(stage="RESULT_GENERATION", status="ok"))
            stages.append(StageResult(stage="REQUIRES_REVIEW" if classification == "WARNING" else "COMPLETED", status="ok"))
            return VerificationReport(classification=classification, headline=headline(classification, ordered, gate), findings=ordered, stage_results=stages,
                                      mandatory_checks=gate, rule_traces=traces, explanation=text, checks_performed=checks,
                                      additional_information_required=todo, engine_version=ENGINE_VERSION, input_hash=digest)
        except Exception as exc:  # noqa: BLE001 - a technical failure must never become SAFE
            stages.append(StageResult(stage="FAILED", status="error", details={"error": f"{type(exc).__name__}: {exc}"}))
            text = generate_explanation(classification="FAILED", findings=findings, stage_results=stages, checks_performed=checks + ["technical_failure"],
                                        additional_information_required=additional + ["Investigate verification failure"])
            return VerificationReport(classification="FAILED", headline=headline("FAILED", findings, []), findings=findings, stage_results=stages,
                                      rule_traces=traces, explanation=text, checks_performed=checks, additional_information_required=additional,
                                      engine_version=ENGINE_VERSION, input_hash=digest)
