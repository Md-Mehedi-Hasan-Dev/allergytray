# Verification Engine Specification

## Pipeline stages

1. Patient profile retrieval
2. Meal and recipe retrieval
3. Ingredient normalization
4. Ingredient composition resolution
5. Allergy conflict detection
6. Cross-contact evaluation
7. Medical condition evaluation
8. Therapeutic diet evaluation
9. Nutritional evaluation
10. Rule conflict resolution
11. Safety classification
12. Explanation generation

## Classification

| Result | Meaning |
|--------|---------|
| SAFE | Profile complete enough, identities/compositions verified, no confirmed critical conflicts, mandatory checks pass |
| WARNING | Uncertainty, incompleteness, or non-critical issues requiring review (not approval) |
| UNSAFE | Confirmed allergy/component/critical restriction/cross-contact conflict |
| FAILED | Technical failure — never SAFE |

## Conflict categories

- direct_ingredient_match
- confirmed_allergenic_component
- validated_derivative_conflict
- cross_contact_conflict
- shared_equipment_conflict
- unknown_ingredient / unverified_ingredient_identity
- incomplete_ingredient_composition
- unknown_allergy_status
- physician_prescribed_contraindication
- therapeutic_diet_violation
- nutritional_target_deviation
- incomplete_nutrition_data / incomplete_cross_contact_info

## Deployment

FastAPI service at `/v1/verify` authenticated by `X-Internal-Token`.
Django persists request/run/findings/traces and syncs meal workflow state.
