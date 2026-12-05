"""Conflict resolution with fixed precedence. All findings are preserved; they are only ordered.
A positive result from any other component must never override a confirmed allergy conflict."""
from __future__ import annotations

from typing import List

from verification_service.schemas.verification import Finding

PRECEDENCE = [
    "direct_ingredient_match", "confirmed_allergenic_component", "validated_derivative_conflict", "cross_contact_conflict",
    "shared_equipment_conflict", "physician_prescribed_contraindication", "therapeutic_diet_violation", "nutritional_target_deviation",
    "possible_allergen_exposure", "cross_contact_possible", "allergy_profile_unverified", "unknown_allergy_status",
    "inconsistent_allergy_documentation", "unverified_ingredient_identity", "incomplete_ingredient_composition", "empty_recipe",
    "incomplete_recipe", "incomplete_cross_contact_info", "restriction_unverifiable", "therapeutic_diet_unverifiable",
    "incomplete_nutrition_data", "estimated_nutrition_data", "nutrition_data_quality", "rule_configuration_error",
    "ingredient_graph_cycle", "ingredient_graph_truncated",
]
_SEV = {"critical": 0, "warning": 1, "info": 2}


def _rank(f: Finding):
    try:
        idx = PRECEDENCE.index(f.conflict_category)
    except ValueError:
        idx = len(PRECEDENCE)
    return (_SEV.get(f.severity, 3), idx)


def resolve_conflicts(findings: List[Finding]) -> List[Finding]:
    return sorted(findings, key=_rank)
