"""Allergy conflict detection - deterministic, evidence-based, recall-first.

A missed allergen is far worse than a false alarm, so every way an allergen could reach the meal produces a finding:
  direct_ingredient_match          the meal ingredient IS the allergen
  confirmed_allergenic_component   validated 'confirmed allergenic component' link
  validated_derivative_conflict    validated contains / derived_from / is_a path (any depth)
  possible_allergen_exposure       reachable only through UNVALIDATED or weak links -> WARNING, never silent
Only validated + definitive paths and confirmed allergies may yield critical findings. Fuzzy name similarity is never used.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

from verification_service.engine.graph import Exposure, describe_path
from verification_service.schemas.verification import Finding, VALID_DOC_STATUSES

ACTIVE_STATUSES = {"confirmed", "suspected", "unverified"}   # ruled_out / inactive never count
DEFINITIVE_COMPONENT = "confirmed_allergenic_component"


def active_allergies(allergies: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [a for a in allergies if a.get("is_active", True) and a.get("verification_status") in ACTIVE_STATUSES]


def evaluate_documentation(*, patient_id: str, meal_id: str, status: str, allergies: List[Dict[str, Any]],
                           profile_verified: bool = True) -> Dict[str, Any]:
    """An empty list is never 'no allergies'; contradictions and unverified profiles are flagged."""
    findings: List[Finding] = []
    additional: List[str] = []
    active = active_allergies(allergies)

    def warn(rule_id: str, category: str, text: str, todo: str) -> None:
        findings.append(Finding(patient_id=patient_id, meal_id=meal_id, conflict_category=category, severity="warning",
                                rule_id=rule_id, evidence_source="patient_profile", explanation=text))
        additional.append(todo)

    if not profile_verified:
        warn("ALG-DOC-05", "allergy_profile_unverified",
             "The patient's allergy profile has not been verified by a physician (or has changed since it was). Only a VERIFIED profile can clear a meal.",
             "Have a physician review and verify the allergy profile")
    if status not in VALID_DOC_STATUSES:
        warn("ALG-DOC-03", "unknown_allergy_status", f"Allergy documentation status '{status}' is not recognised and is treated as unknown.",
             "Set a valid allergy documentation status")
    elif status in {"unknown", "incomplete"}:
        warn("ALG-DOC-01", "unknown_allergy_status",
             f"Patient allergy documentation status is '{status}'. An empty or incomplete allergy list must never be treated as no allergies.",
             "Complete and verify patient allergy documentation")
    elif status == "no_known_allergy" and active:
        names = ", ".join(a.get("original_recorded_name", "?") for a in active)
        warn("ALG-DOC-02", "inconsistent_allergy_documentation", f"Status says 'no known allergy' but active allergy records exist ({names}).",
             "Resolve the contradiction between allergy status and allergy records")
    elif status == "known_allergies" and not active:
        warn("ALG-DOC-04", "inconsistent_allergy_documentation", "Status says 'known allergies' but there are no active allergy records.",
             "Add the documented allergies or correct the allergy status")
    return {"findings": findings, "additional_information_required": additional}


def evaluate_allergies(*, patient_id: str, meal_id: str, allergy_documentation_status: str, allergies: List[Dict[str, Any]],
                       resolved_compositions: List[Dict[str, Any]], normalized_ingredients: List[Dict[str, Any]], exposure: Exposure,
                       profile_verified: bool = True, taxonomy_parents: Optional[Dict[str, Set[str]]] = None,
                       quantity_issues: bool = True) -> Dict[str, Any]:
    findings: List[Finding] = []
    additional: List[str] = []
    doc = evaluate_documentation(patient_id=patient_id, meal_id=meal_id, status=allergy_documentation_status, allergies=allergies,
                                 profile_verified=profile_verified)
    findings.extend(doc["findings"])
    additional.extend(doc["additional_information_required"])
    active = active_allergies(allergies)

    if not normalized_ingredients:
        findings.append(Finding(patient_id=patient_id, meal_id=meal_id, conflict_category="empty_recipe", severity="warning", rule_id="ALG-REC-01",
                                evidence_source="recipe", explanation="The recipe has no ingredients, so nothing can be verified."))
        additional.append("Add the recipe ingredients")
    elif quantity_issues:
        for ing in [i for i in normalized_ingredients if not i.get("quantity") or float(i.get("quantity") or 0) <= 0]:
            findings.append(Finding(patient_id=patient_id, meal_id=meal_id, ingredient_id=ing.get("matched_ingredient_id"),
                                    conflict_category="incomplete_recipe", severity="warning", rule_id="ALG-REC-02", evidence_source="recipe",
                                    explanation=f"Quantity is missing or not positive for '{ing.get('original_input')}'."))
            additional.append(f"Enter a quantity for '{ing.get('original_input')}'")

    for ing in normalized_ingredients:
        if not ing.get("matched_ingredient_id"):
            findings.append(Finding(patient_id=patient_id, meal_id=meal_id, conflict_category="unverified_ingredient_identity", severity="warning",
                                    matching_method=ing.get("matching_method", ""), rule_id="ALG-ID-01",
                                    explanation=f"Ingredient identity unresolved for '{ing.get('original_input')}'."))
            additional.append(f"Confirm identity for ingredient '{ing.get('original_input')}'")
    for res in resolved_compositions:
        if res.get("composition_status") == "unverified":
            findings.append(Finding(patient_id=patient_id, meal_id=meal_id, ingredient_id=res.get("ingredient_id"),
                                    conflict_category="incomplete_ingredient_composition", severity="warning", rule_id="ALG-COMP-01",
                                    explanation=f"Composition of '{res.get('name')}' is unverified, so hidden allergens cannot be ruled out."))
            additional.append(f"Verify composition of '{res.get('name')}'")

    meal_ids = [str(i["matched_ingredient_id"]) for i in normalized_ingredients if i.get("matched_ingredient_id")]
    seen: Set[tuple] = set()
    for a in active:
        aid = str(a.get("ingredient_id") or "")
        confirmed = a.get("verification_status") == "confirmed"
        label = a.get("original_recorded_name") or aid
        status_txt = a.get("verification_status")
        if not aid:
            hit = [i for i in normalized_ingredients if a.get("normalized_identity") and i.get("normalized_input") == a.get("normalized_identity")]
            extra = f" A meal ingredient has the same name ('{hit[0].get('original_input')}')." if hit else ""
            findings.append(Finding(patient_id=patient_id, meal_id=meal_id, allergy_id=a.get("allergy_id"),
                                    conflict_category="unverified_ingredient_identity", severity="warning", rule_id="ALG-ID-02",
                                    matching_method="name_equality" if hit else "",
                                    explanation=f"Allergy '{label}' is not linked to a registry ingredient, so it cannot be matched reliably.{extra}"))
            additional.append(f"Link allergy '{label}' to a registered ingredient")
            continue
        for iid in meal_ids:
            key = (a.get("allergy_id"), iid)
            if key in seen:
                continue
            if iid == aid:
                seen.add(key)
                findings.append(Finding(patient_id=patient_id, meal_id=meal_id, ingredient_id=iid, allergy_id=a.get("allergy_id"),
                                        conflict_category="direct_ingredient_match", severity="critical" if confirmed else "warning",
                                        matching_method="ingredient_id_exact", evidence_source="patient_allergy", rule_id="ALG-DIRECT-01",
                                        explanation=f"Meal contains '{exposure.name(iid)}', which is the patient's {status_txt} allergen '{label}'.",
                                        metadata={"allergy_severity": a.get("severity"), "allergy_status": status_txt}))
                continue
            reach = exposure.reach(iid, aid)
            if reach is not None:
                seen.add(key)
                trail = describe_path(exposure, iid, reach.path)
                if reach.strength == "definitive":
                    has_component = any(e.type == DEFINITIVE_COMPONENT for e in reach.path)
                    findings.append(Finding(patient_id=patient_id, meal_id=meal_id, ingredient_id=iid, allergy_id=a.get("allergy_id"),
                                            conflict_category="confirmed_allergenic_component" if has_component else "validated_derivative_conflict",
                                            severity="critical" if confirmed else "warning", matching_method="validated_relationship_path",
                                            evidence_source="ingredient_relationships", rule_id="ALG-COMP-02" if has_component else "ALG-REL-01",
                                            explanation=f"Validated link to the patient's {status_txt} allergen '{label}': {trail}.",
                                            metadata={"path": trail, "depth": reach.depth, "allergy_status": status_txt}))
                else:
                    findings.append(Finding(patient_id=patient_id, meal_id=meal_id, ingredient_id=iid, allergy_id=a.get("allergy_id"),
                                            conflict_category="possible_allergen_exposure", severity="warning",
                                            matching_method="unvalidated_relationship_path", evidence_source="ingredient_relationships",
                                            rule_id="ALG-POSS-01",
                                            explanation=f"Possible exposure to '{label}' through an unvalidated or 'may contain' link: {trail}. Not proven, but it cannot be ruled out.",
                                            metadata={"path": trail, "depth": reach.depth, "allergy_status": status_txt}))
                    additional.append(f"Verify the relationship between '{exposure.name(iid)}' and '{label}'")
                continue
            if iid in (taxonomy_parents or {}).get(aid, set()):     # generic ingredient may include the specific allergen
                seen.add(key)
                findings.append(Finding(patient_id=patient_id, meal_id=meal_id, ingredient_id=iid, allergy_id=a.get("allergy_id"),
                                        conflict_category="possible_allergen_exposure", severity="warning", matching_method="taxonomy_generic",
                                        evidence_source="ingredient_taxonomy", rule_id="ALG-POSS-02",
                                        explanation=f"'{exposure.name(iid)}' is a generic category that may include the patient's allergen '{label}'.",
                                        metadata={"allergy_status": status_txt}))
                additional.append(f"Specify which '{exposure.name(iid)}' is used")

    if exposure.cycles:
        findings.append(Finding(patient_id=patient_id, meal_id=meal_id, conflict_category="ingredient_graph_cycle", severity="warning",
                                rule_id="ALG-GRAPH-01", evidence_source="ingredient_relationships",
                                explanation="The ingredient relationship graph contains a cycle; traversal stopped safely but the relationships need correction.",
                                metadata={"cycles": exposure.cycles[:3]}))
        additional.append("Fix the cyclic ingredient relationship")
    if exposure.truncated:
        findings.append(Finding(patient_id=patient_id, meal_id=meal_id, conflict_category="ingredient_graph_truncated", severity="warning",
                                rule_id="ALG-GRAPH-02", evidence_source="ingredient_relationships",
                                explanation="The relationship graph was deeper than the traversal limit; some derived allergens may not have been examined."))
        additional.append("Review the depth of ingredient relationships")
    return {"findings": findings, "additional_information_required": additional}
