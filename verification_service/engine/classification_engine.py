"""SAFE / WARNING / UNSAFE classification:  UNSAFE > WARNING > SAFE  (FAILED = technical failure, never SAFE).
SAFE is a *gate*, not a default: every mandatory check must pass AND there must be no critical/warning finding."""
from __future__ import annotations

from typing import Dict, List, Optional, Set

from verification_service.schemas.verification import Finding, MandatoryCheck

_GROUPS: Dict[str, Set[str]] = {
    "allergy_documentation": {"unknown_allergy_status", "inconsistent_allergy_documentation", "allergy_profile_unverified"},
    "recipe_complete": {"empty_recipe", "incomplete_recipe"},
    "ingredients_identified": {"unverified_ingredient_identity", "unknown_ingredient"},
    "compositions_verified": {"incomplete_ingredient_composition"},
    "no_unresolved_exposure": {"possible_allergen_exposure", "ingredient_graph_cycle", "ingredient_graph_truncated"},
    "cross_contact": {"incomplete_cross_contact_info", "cross_contact_possible"},
    "rules_evaluable": {"restriction_unverifiable", "therapeutic_diet_unverifiable", "rule_configuration_error"},
    "nutrition_verified": {"incomplete_nutrition_data", "estimated_nutrition_data", "nutrition_data_quality"},
    "no_deviations": {"nutritional_target_deviation", "physician_prescribed_contraindication", "therapeutic_diet_violation"},
}
_LABELS = {
    "profile_complete": "Patient profile is complete enough",
    "allergy_documentation": "Allergy status is documented, consistent and the profile is verified",
    "recipe_complete": "Recipe has ingredients with quantities",
    "ingredients_identified": "Every ingredient is identified in the registry",
    "compositions_verified": "Every ingredient composition is verified",
    "no_unresolved_exposure": "No unresolved possible exposure to a patient allergen",
    "cross_contact": "Cross-contact declared, reviewed and verified",
    "rules_evaluable": "All prescribed rules could be evaluated",
    "nutrition_verified": "Nutrition data are complete and verified",
    "no_deviations": "No restriction, diet or nutrition-target deviations",
    "no_critical": "No confirmed critical conflict",
}


def build_mandatory_checks(findings: List[Finding], *, profile_complete: bool, allergy_documentation_status: str) -> List[MandatoryCheck]:
    cats: Dict[str, List[Finding]] = {}
    for f in findings:
        cats.setdefault(f.conflict_category, []).append(f)

    def failing(group: str) -> List[Finding]:
        return [f for c in _GROUPS[group] for f in cats.get(c, []) if f.severity in {"warning", "critical"}]

    checks = [MandatoryCheck(id="profile_complete", label=_LABELS["profile_complete"], passed=bool(profile_complete),
                             detail="" if profile_complete else "Height, weight or allergy status is missing")]
    for gid in _GROUPS:
        bad = failing(gid)
        passed = not bad
        detail = "" if passed else f"{len(bad)} issue(s): " + "; ".join(sorted({f.conflict_category for f in bad}))
        if gid == "allergy_documentation" and allergy_documentation_status not in {"known_allergies", "no_known_allergy"}:
            passed, detail = False, detail or f"Allergy status is '{allergy_documentation_status}'"
        checks.append(MandatoryCheck(id=gid, label=_LABELS[gid], passed=passed, detail=detail))
    crit = [f for f in findings if f.severity == "critical"]
    checks.append(MandatoryCheck(id="no_critical", label=_LABELS["no_critical"], passed=not crit, detail="" if not crit else f"{len(crit)} critical finding(s)"))
    return checks


def classify(findings: List[Finding], *, profile_complete: bool, allergy_documentation_status: str, technical_failure: bool = False,
             checks: Optional[List[MandatoryCheck]] = None) -> str:
    if technical_failure:
        return "FAILED"
    if any(f.severity == "critical" for f in findings):
        return "UNSAFE"
    checks = checks if checks is not None else build_mandatory_checks(findings, profile_complete=profile_complete,
                                                                      allergy_documentation_status=allergy_documentation_status)
    if any(f.severity == "warning" for f in findings) or not all(c.passed for c in checks):
        return "WARNING"
    return "SAFE"
