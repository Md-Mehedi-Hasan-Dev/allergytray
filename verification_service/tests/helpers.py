"""Builders for engine tests. The default request is a genuinely clean case that classifies SAFE."""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Optional

from verification_service.engine.orchestrator import VerificationOrchestrator
from verification_service.schemas.verification import VerificationCheckRequest

CLEAN_NUTRITION = {"overall_status": "VERIFIED", "nutrients": {
    "energy_kcal": {"value": 450.0, "status": "VERIFIED"}, "sodium_mg": {"value": 300.0, "status": "VERIFIED"}, "protein_g": {"value": 25.0, "status": "VERIFIED"}}}


def ing(iid: str, name: Optional[str] = None, qty: float = 100, verified: bool = True) -> Dict[str, Any]:
    return {"ingredient_id": iid, "name": name or iid, "quantity": qty, "unit": "g",
            "verification_status": "verified" if verified else "unverified", "composition_verified": verified}


def allergy(iid: Optional[str], status: str = "confirmed", severity: str = "severe", name: Optional[str] = None, aid: Optional[str] = None):
    return {"allergy_id": aid or f"al-{iid}", "ingredient_id": iid, "original_recorded_name": name or (iid or "x"),
            "normalized_identity": (name or iid or "x").lower(), "severity": severity, "verification_status": status}


def rel(src: str, dst: str, typ: str = "derived_from", validated: bool = True, definitive: Optional[bool] = None) -> Dict[str, Any]:
    return {"source_ingredient_id": src, "target_ingredient_id": dst, "relationship_type": typ, "is_clinically_validated": validated,
            "creates_definitive_allergy_conflict": validated if definitive is None else definitive}


def request(*, allergies: Optional[List[Dict]] = None, status: Optional[str] = None, ingredients: Optional[List[Dict]] = None,
            graph: Optional[List[Dict]] = None, components: Optional[List[Dict]] = None, cross_contact: Optional[List[Dict]] = None,
            reviewed: bool = True, nutrition: Optional[Dict] = None, constraints: Optional[List[Dict]] = None,
            restrictions: Optional[List[Dict]] = None, conditions: Optional[List[Dict]] = None, targets: Optional[List[Dict]] = None,
            profile_complete: bool = True, profile_verified: bool = True, names: Optional[Dict[str, str]] = None,
            texture: Optional[str] = None) -> VerificationCheckRequest:
    allergies = [] if allergies is None else allergies
    if status is None:
        status = "known_allergies" if allergies else "no_known_allergy"
    return VerificationCheckRequest.model_validate({
        "patient": {"patient_id": "p1", "allergy_documentation_status": status, "allergies": allergies, "profile_complete": profile_complete,
                    "allergy_profile_verified": profile_verified, "therapeutic_constraints": constraints or [],
                    "dietary_restrictions": restrictions or [], "medical_conditions": conditions or [], "nutrition_targets": targets or []},
        "meal": {"meal_id": "m1", "meal_version_id": "mv1", "name": "Test meal", "texture": texture,
                 "ingredients": ingredients if ingredients is not None else [ing("rice", "Rice"), ing("chicken", "Chicken")],
                 "cross_contact": cross_contact or [], "cross_contact_reviewed": reviewed,
                 "nutrition": deepcopy(CLEAN_NUTRITION) if nutrition is None else nutrition,
                 "relationship_graph": graph or [], "allergen_components": components or [], "ingredient_names": names or {}}})


def run(**kw):
    return VerificationOrchestrator().run(request(**kw))


def cats(report) -> List[str]:
    return [f.conflict_category for f in report.findings]
