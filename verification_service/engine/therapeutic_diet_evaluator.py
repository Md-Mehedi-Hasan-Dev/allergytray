"""Therapeutic diet evaluation on the three-valued interpreter. Expressions describe the COMPLIANT condition:
TRUE passes; FALSE is a violation (critical -> UNSAFE, warning -> WARNING); UNKNOWN -> WARNING asking for data (never a pass, never
a fake violation); a malformed expression is a configuration error -> WARNING. daily/weekly scopes are evaluated by the planner/tracking."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from verification_service.engine.rules import Tri, evaluate_safe
from verification_service.schemas.verification import Finding


def evaluate_therapeutic_diets(*, patient_id: str, meal_id: str, constraints: List[Dict[str, Any]], meal_context: Dict[str, Any],
                               ingredients: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    findings: List[Finding] = []
    traces: List[Dict[str, Any]] = []
    additional: List[str] = []
    for c in constraints:
        cid, name, scope = str(c.get("constraint_id")), c.get("name"), c.get("scope", "per_meal")
        critical = c.get("severity") == "critical"
        expr = c.get("expression") or {}
        if scope in {"daily", "weekly"}:
            traces.append({"rule_id": cid, "rule_name": name, "passed": None, "result": "NOT_EVALUATED_AT_MEAL_LEVEL",
                           "details": {"scope": scope, "note": "Evaluated by the planner / intake tracking."}})
            continue
        contexts = [(None, meal_context)]
        if scope == "per_ingredient":
            contexts = [(ing.get("original_input") or ing.get("name"), {**meal_context, "ingredient": ing}) for ing in (ingredients or [])] or [(None, meal_context)]
        for subject, ctx in contexts:
            result, trace, error = evaluate_safe(expr, ctx)
            label = f"{name}" + (f" [{subject}]" if subject else "")
            traces.append({"rule_id": cid, "rule_name": label, "passed": {Tri.TRUE: True, Tri.FALSE: False}.get(result), "result": result.value,
                           "details": {"scope": scope, "severity": c.get("severity"), "diet": c.get("diet_code"), "evaluation": trace, "error": error}})
            if error:
                findings.append(Finding(patient_id=patient_id, meal_id=meal_id, conflict_category="rule_configuration_error", severity="warning",
                                        rule_id=cid, evidence_source="therapeutic_diet_constraints",
                                        explanation=f"Therapeutic rule '{label}' is malformed ({error}) and could not be evaluated."))
                additional.append(f"Fix the configuration of rule '{name}'")
            elif result is Tri.FALSE:
                findings.append(Finding(patient_id=patient_id, meal_id=meal_id, conflict_category="therapeutic_diet_violation",
                                        severity="critical" if critical else "warning", rule_id=cid, evidence_source="therapeutic_diet_constraints",
                                        matching_method="rule_expression", explanation=f"Therapeutic diet constraint violated: {label}.",
                                        metadata={"evaluation": trace}))
            elif result is Tri.UNKNOWN:
                findings.append(Finding(patient_id=patient_id, meal_id=meal_id, conflict_category="therapeutic_diet_unverifiable", severity="warning",
                                        rule_id=cid, evidence_source="therapeutic_diet_constraints",
                                        explanation=f"Cannot prove compliance with '{label}': required data are missing or incomplete.",
                                        metadata={"evaluation": trace}))
                additional.append(f"Provide the data needed to evaluate '{name}'")
    return {"findings": findings, "rule_traces": traces, "additional_information_required": additional}
