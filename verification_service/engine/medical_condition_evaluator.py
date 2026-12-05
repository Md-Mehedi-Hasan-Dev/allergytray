"""Physician-prescribed restrictions and condition rules. Individual prescriptions come first; a diagnosis label alone never implies
a diet. A condition contributes only when a hospital-approved rule is attached (`rule_expression`, describing the COMPLIANT state).
Restriction types: ingredient (matched against the meal AND everything it reaches through the relationship graph),
nutrient {"max","min"} (bound-aware), texture {"allowed":[...]}, or any type with a three-valued `expression`."""
from __future__ import annotations

from typing import Any, Dict, List, Set

from verification_service.engine.rules import Tri, evaluate_safe
from verification_service.schemas.verification import Finding


def _norm(s: Any) -> str:
    return " ".join(str(s or "").casefold().split())


def _finding(patient_id, meal_id, severity, rule_id, text, category="physician_prescribed_contraindication", **extra):
    return Finding(patient_id=patient_id, meal_id=meal_id, conflict_category=category, severity=severity, rule_id=rule_id,
                   evidence_source=extra.pop("evidence_source", "patient_dietary_restrictions"), explanation=text, **extra)


def evaluate_medical_conditions(*, patient_id: str, meal_id: str, medical_conditions: List[Dict[str, Any]],
                                dietary_restrictions: List[Dict[str, Any]], meal_context: Dict[str, Any]) -> Dict[str, Any]:
    findings: List[Finding] = []
    traces: List[Dict[str, Any]] = []
    additional: List[str] = []
    definitive_ids: Set[str] = set(map(str, meal_context.get("definitive_ids", [])))
    possible_ids: Set[str] = set(map(str, meal_context.get("possible_ids", [])))
    definitive_names: Set[str] = set(map(_norm, meal_context.get("definitive_names", [])))
    possible_names: Set[str] = set(map(_norm, meal_context.get("possible_names", [])))
    nutrients = meal_context.get("nutrients", {})

    for r in dietary_restrictions:
        if not r.get("is_active", True):
            continue
        rid = f"MED-REST-{r.get('id', 'x')}"
        rtype, op = r.get("restriction_type"), (r.get("operator") or "prohibit").lower()
        target, tname = str(r.get("target_key") or ""), _norm(r.get("target_key"))
        sev = "critical" if r.get("is_critical") else "warning"
        state, detail = "pass", ""
        if r.get("expression"):
            res, _t, err = evaluate_safe(r["expression"], {**meal_context, "restriction": r, "nutrients": nutrients})
            if err:
                state, detail = "unknown", f"malformed expression: {err}"
            elif res is Tri.FALSE:
                state, detail = "violated", "custom rule evaluated to FALSE"
            elif res is Tri.UNKNOWN:
                state, detail = "unknown", "custom rule could not be evaluated with the available data"
        elif rtype == "ingredient":
            hit_def = target in definitive_ids or tname in definitive_names
            hit_pos = target in possible_ids or tname in possible_names
            if op == "require":
                if not hit_def:
                    state, detail = ("violated", f"required ingredient '{target}' is not present") if not hit_pos else ("unknown", "required ingredient only possibly present")
            elif hit_def:
                state, detail = "violated", f"prohibited ingredient '{target}' is present (directly or through a validated link)"
            elif hit_pos:
                state, detail = "unknown", f"'{target}' may be present through an unvalidated or 'may contain' link"
        elif rtype == "nutrient":
            val = r.get("value") or {}
            parts = []
            if val.get("max") is not None:
                parts.append({"op": "LTE", "args": [{"var": f"nutrients.{target}.value"}, float(val["max"])]})
            if val.get("min") is not None:
                parts.append({"op": "GTE", "args": [{"var": f"nutrients.{target}.value"}, float(val["min"])]})
            if not parts:
                state, detail = "unknown", "nutrient restriction has no max/min value"
            else:
                res, _t, _e = evaluate_safe({"op": "AND", "args": parts}, {"nutrients": nutrients})
                if res is Tri.FALSE:
                    state, detail = "violated", f"{target} limit exceeded"
                elif res is Tri.UNKNOWN:
                    state, detail = "unknown", f"{target} is missing or incomplete, compliance cannot be proven"
        elif rtype == "texture":
            allowed = [_norm(x) for x in (r.get("value") or {}).get("allowed", [])]
            texture = _norm(meal_context.get("texture"))
            if not allowed:
                state, detail = "unknown", "texture restriction lists no allowed textures"
            elif not texture:
                state, detail = "unknown", "meal texture is not recorded"
            elif texture not in allowed:
                state, detail = "violated", f"meal texture '{texture}' is not in {allowed}"
        else:
            state, detail = "unknown", f"restriction type '{rtype}' has no evaluator and was not checked"
        traces.append({"rule_id": rid, "rule_name": f"{rtype}:{target}", "passed": {"pass": True, "violated": False}.get(state), "result": state.upper(),
                       "details": {"operator": op, "critical": r.get("is_critical"), "note": detail}})
        if state == "violated":
            findings.append(_finding(patient_id, meal_id, sev, rid, f"Physician-prescribed restriction violated ({rtype} '{target}'): {detail}."))
        elif state == "unknown":
            findings.append(_finding(patient_id, meal_id, "warning", rid, f"Cannot confirm compliance with prescribed restriction ({rtype} '{target}'): {detail}.",
                                     category="restriction_unverifiable"))
            additional.append(f"Resolve uncertainty for restriction '{target}'")

    for cond in medical_conditions:
        code = cond.get("condition_code") or "x"
        rid = f"MED-COND-{code}"
        rule = cond.get("rule_expression")
        if not rule:
            traces.append({"rule_id": rid, "rule_name": cond.get("condition_name"), "passed": None, "result": "NO_RULE",
                           "details": {"note": "No hospital-approved rule is attached to this condition; the diagnosis alone implies no restriction."}})
            continue
        res, trace, err = evaluate_safe(rule, {**meal_context, "condition": cond, "nutrients": nutrients})
        traces.append({"rule_id": rid, "rule_name": cond.get("condition_name"), "passed": {Tri.TRUE: True, Tri.FALSE: False}.get(res), "result": res.value,
                       "details": {"evaluation": trace, "error": err, "severity": cond.get("rule_severity")}})
        sev = "critical" if cond.get("rule_severity") == "critical" else "warning"
        if err:
            findings.append(_finding(patient_id, meal_id, "warning", rid, f"The rule for {cond.get('condition_name')} is malformed ({err}).",
                                     category="rule_configuration_error", evidence_source="medical_condition_rules"))
        elif res is Tri.FALSE:
            findings.append(_finding(patient_id, meal_id, sev, rid, f"Rule for medical condition '{cond.get('condition_name')}' is violated.",
                                     evidence_source="medical_condition_rules"))
        elif res is Tri.UNKNOWN:
            findings.append(_finding(patient_id, meal_id, "warning", rid, f"Cannot confirm compliance with the rule for '{cond.get('condition_name')}': data missing.",
                                     category="restriction_unverifiable", evidence_source="medical_condition_rules"))
            additional.append(f"Provide data to evaluate the '{cond.get('condition_name')}' rule")
    return {"findings": findings, "rule_traces": traces, "additional_information_required": additional}
