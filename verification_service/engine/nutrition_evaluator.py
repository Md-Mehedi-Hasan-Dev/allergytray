"""Nutrition evaluation - missing data is never zero. A complete `value`, or (some ingredient lacks a figure) `value=None` with a
`lower_bound`. Missing figures only ADD to a total, so a lower bound above a maximum proves a violation; a partial sum never proves a
minimum is met. The three-valued interpreter does this interval reasoning."""
from __future__ import annotations

from typing import Any, Dict, List

from verification_service.engine.rules import Tri, evaluate_safe
from verification_service.schemas.verification import Finding

MEAL_PERIODS = {"per_meal", "meal", "per_serving"}


def evaluate_nutrition(*, patient_id: str, meal_id: str, nutrition: Dict[str, Any], targets: List[Dict[str, Any]]) -> Dict[str, Any]:
    findings: List[Finding] = []
    additional: List[str] = []
    traces: List[Dict[str, Any]] = []
    overall = nutrition.get("overall_status", "UNKNOWN")
    nutrients = nutrition.get("nutrients") or {}

    def add(sev, rule_id, category, text):
        findings.append(Finding(patient_id=patient_id, meal_id=meal_id, conflict_category=category, severity=sev, rule_id=rule_id,
                                evidence_source="nutrition_calculation", explanation=text))

    if overall in {"INCOMPLETE", "UNKNOWN"} or nutrition.get("ingredients_missing_nutrition"):
        add("warning", "NUT-01", "incomplete_nutrition_data", "Nutritional data are incomplete or unknown. Missing nutrient values are never treated as zero.")
        additional.append("Complete verified nutrition data for the meal's ingredients")
    elif overall == "ESTIMATED":
        add("warning", "NUT-06", "estimated_nutrition_data", "Nutritional values are estimated (not verified), so limits cannot be confirmed with certainty.")
        additional.append("Verify nutrition data for the meal's ingredients")
    for flag in nutrition.get("quality_flags") or []:
        add("warning", "NUT-07", "nutrition_data_quality", f"Nutrition data quality problem: {flag}")
        additional.append("Correct or replace the suspect nutrition record")

    for t in targets:
        code, period, approved = t.get("nutrient_code"), t.get("period"), t.get("is_approved", True)
        sev = "warning" if approved else "info"
        tag = "" if approved else " (advisory: target not clinician-approved)"
        checks = []
        if t.get("max_value") is not None:
            checks.append(("max", {"op": "LTE", "args": [{"var": f"nutrients.{code}.value"}, float(t["max_value"])]}, t["max_value"]))
        if t.get("min_value") is not None and period in MEAL_PERIODS:
            checks.append(("min", {"op": "GTE", "args": [{"var": f"nutrients.{code}.value"}, float(t["min_value"])]}, t["min_value"]))
        for kind, expr, limit in checks:
            res, trace, _ = evaluate_safe(expr, {"nutrients": nutrients})
            traces.append({"rule_id": f"NUT-{kind.upper()}-{code}-{period}", "rule_name": f"{code} {kind} {limit} ({period})",
                           "passed": {Tri.TRUE: True, Tri.FALSE: False}.get(res), "result": res.value, "details": {"evaluation": trace}})
            if period in MEAL_PERIODS:
                if res is Tri.FALSE:
                    add(sev, "NUT-03" if kind == "max" else "NUT-04", "nutritional_target_deviation",
                        f"{code} is {'above the maximum' if kind == 'max' else 'below the minimum'} of {limit}{tag}.")
                elif res is Tri.UNKNOWN:
                    add("warning" if approved else "info", "NUT-02", "incomplete_nutrition_data", f"Cannot evaluate the {code} {kind} target: value missing or incomplete{tag}.")
            elif kind == "max" and res is Tri.FALSE:
                add(sev, "NUT-05", "nutritional_target_deviation", f"This single meal already exceeds the daily maximum for {code} ({limit}){tag}.")
    return {"findings": findings, "additional_information_required": additional, "rule_traces": traces}
