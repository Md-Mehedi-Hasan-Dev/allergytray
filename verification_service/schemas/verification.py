from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

ENGINE_VERSION = "2.0.0"

# Allergy documentation statuses the engine understands. Anything else is treated as "unknown":
# a typo must never be able to look like "no allergies".
VALID_DOC_STATUSES = {"known_allergies", "no_known_allergy", "unknown", "incomplete"}


class IngredientInput(BaseModel):
    ingredient_id: Optional[str] = None
    name: Optional[str] = None
    category: Optional[str] = None
    quantity: Optional[float] = None
    unit: Optional[str] = None
    verification_status: Optional[str] = None
    composition_verified: bool = False
    alias_candidates: List[Dict[str, Any]] = Field(default_factory=list)


class AllergyInput(BaseModel):
    allergy_id: str
    ingredient_id: Optional[str] = None
    normalized_identity: Optional[str] = None
    original_recorded_name: str
    severity: str = "unknown"
    verification_status: str = "unverified"
    is_active: bool = True


class CrossContactInput(BaseModel):
    allergen_ingredient_id: str
    risk_level: str = "possible"          # none | possible | significant | confirmed
    shared_equipment: bool = False
    is_verified: bool = False
    declaration_text: str = ""


class TherapeuticConstraintInput(BaseModel):
    constraint_id: str
    name: str
    scope: str = "per_meal"               # per_meal | per_serving | per_ingredient | daily | weekly
    severity: str = "critical"
    expression: Dict[str, Any]
    diet_code: Optional[str] = None


class NutritionTargetInput(BaseModel):
    nutrient_code: str
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    target_value: Optional[float] = None
    unit: str = ""
    period: str = "daily"
    is_approved: bool = True              # unapproved targets are advisory only


class PatientProfileInput(BaseModel):
    patient_id: str
    allergy_documentation_status: str
    allergies: List[AllergyInput] = Field(default_factory=list)
    medical_conditions: List[Dict[str, Any]] = Field(default_factory=list)
    dietary_restrictions: List[Dict[str, Any]] = Field(default_factory=list)
    therapeutic_constraints: List[TherapeuticConstraintInput] = Field(default_factory=list)
    nutrition_targets: List[NutritionTargetInput] = Field(default_factory=list)
    profile_complete: bool = False
    # The allergy profile lifecycle state is VERIFIED (physician-reviewed). Anything else cannot clear a meal.
    allergy_profile_verified: bool = False


class MealInput(BaseModel):
    meal_id: str
    meal_version_id: str
    name: str
    category: Optional[str] = None
    texture: Optional[str] = None
    ingredients: List[IngredientInput]
    cross_contact: List[CrossContactInput] = Field(default_factory=list)
    cross_contact_reviewed: bool = False
    nutrition: Dict[str, Any] = Field(default_factory=dict)
    relationship_graph: List[Dict[str, Any]] = Field(default_factory=list)   # reachable sub-graph, ALL hops
    allergen_components: List[Dict[str, Any]] = Field(default_factory=list)
    ingredient_names: Dict[str, str] = Field(default_factory=dict)


class VerificationCheckRequest(BaseModel):
    patient: PatientProfileInput
    meal: MealInput
    request_id: Optional[str] = None
    max_graph_depth: int = 12


class Finding(BaseModel):
    patient_id: str
    meal_id: str
    ingredient_id: Optional[str] = None
    allergy_id: Optional[str] = None
    conflict_category: str
    severity: str                          # critical | warning | info
    matching_method: str = ""
    evidence_source: str = ""
    rule_id: str = ""
    explanation: str
    metadata: Dict[str, Any] = Field(default_factory=dict)


class StageResult(BaseModel):
    stage: str
    status: str
    details: Dict[str, Any] = Field(default_factory=dict)


class MandatoryCheck(BaseModel):
    id: str
    label: str
    passed: bool
    detail: str = ""


class VerificationReport(BaseModel):
    classification: Literal["SAFE", "WARNING", "UNSAFE", "FAILED"]
    headline: str = ""
    findings: List[Finding]
    stage_results: List[StageResult]
    mandatory_checks: List[MandatoryCheck] = Field(default_factory=list)
    rule_traces: List[Dict[str, Any]] = Field(default_factory=list)
    explanation: str
    checks_performed: List[str] = Field(default_factory=list)
    additional_information_required: List[str] = Field(default_factory=list)
    engine_version: str = ENGINE_VERSION
    input_hash: str = ""
