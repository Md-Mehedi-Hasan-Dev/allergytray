"""Cross-contact evaluation. A declaration says 'this meal may have touched allergen D'; it matters when D is (or definitively
contains / may contain) one of the patient's allergens. Nothing relevant is silent:
  confirmed risk, or significant risk on shared equipment, with a confirmed allergy -> critical
  significant / shared / possible -> warning        none + verified -> passes        unverified declaration -> warning
No declarations AND not attested as reviewed -> warning. A reviewer can attest "reviewed, no cross-contact" to make SAFE reachable."""
from __future__ import annotations

from typing import Any, Dict, List

from verification_service.engine.allergy_evaluator import active_allergies
from verification_service.engine.graph import Exposure, describe_path
from verification_service.schemas.verification import Finding


def evaluate_cross_contact(*, patient_id: str, meal_id: str, allergies: List[Dict[str, Any]], cross_contact: List[Dict[str, Any]],
                           exposure: Exposure, reviewed: bool = False) -> Dict[str, Any]:
    findings: List[Finding] = []
    additional: List[str] = []
    active = [a for a in active_allergies(allergies) if a.get("ingredient_id")]
    if not cross_contact and not reviewed:
        findings.append(Finding(patient_id=patient_id, meal_id=meal_id, conflict_category="incomplete_cross_contact_info", severity="warning",
                                rule_id="XC-01", evidence_source="cross_contact_declarations",
                                explanation="No cross-contact declarations exist and the meal has not been marked as reviewed."))
        additional.append("Document cross-contact declarations, or mark the meal as reviewed with none")
    for decl in cross_contact:
        did = str(decl.get("allergen_ingredient_id") or "")
        risk = decl.get("risk_level", "possible")
        shared = bool(decl.get("shared_equipment"))
        verified = bool(decl.get("is_verified"))
        text = decl.get("declaration_text") or ""
        relevant = False
        for a in active:
            aid = str(a["ingredient_id"])
            hit = "same" if did == aid else exposure.reach(did, aid)
            if hit is None:
                continue
            relevant = True
            confirmed = a.get("verification_status") == "confirmed"
            label = a.get("original_recorded_name") or aid
            via = "" if hit == "same" else f" ({describe_path(exposure, did, hit.path)})"
            if risk == "none":
                continue
            if confirmed and (risk == "confirmed" or (shared and risk == "significant")):
                findings.append(Finding(patient_id=patient_id, meal_id=meal_id, ingredient_id=did, allergy_id=a.get("allergy_id"),
                                        conflict_category="shared_equipment_conflict" if shared else "cross_contact_conflict", severity="critical",
                                        rule_id="XC-02", evidence_source="cross_contact_declarations", matching_method="declaration",
                                        explanation=(text or f"Cross-contact risk '{risk}'") + f" involving the patient's confirmed allergen '{label}'{via}.",
                                        metadata={"shared_equipment": shared, "risk": risk, "is_verified": verified}))
            else:
                findings.append(Finding(patient_id=patient_id, meal_id=meal_id, ingredient_id=did, allergy_id=a.get("allergy_id"),
                                        conflict_category="cross_contact_possible", severity="warning", rule_id="XC-04",
                                        evidence_source="cross_contact_declarations", matching_method="declaration",
                                        explanation=(text or f"Cross-contact risk '{risk}'") + f" involving the patient's allergen '{label}'{via}; needs clinical review.",
                                        metadata={"shared_equipment": shared, "risk": risk, "is_verified": verified}))
                additional.append(f"Review cross-contact risk for '{label}'")
        if not verified:
            findings.append(Finding(patient_id=patient_id, meal_id=meal_id, ingredient_id=did, conflict_category="incomplete_cross_contact_info",
                                    severity="warning", rule_id="XC-03", evidence_source="cross_contact_declarations",
                                    explanation=f"A cross-contact declaration for '{exposure.name(did)}' is not verified."
                                    + ("" if relevant else " (not related to this patient's allergens, but still unverified)")))
            additional.append("Verify the cross-contact declarations")
    return {"findings": findings, "additional_information_required": additional}
