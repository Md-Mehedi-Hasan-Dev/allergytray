# Nutrition Calculation Specification

## Formula

`Nutrient Contribution = (Ingredient Quantity / Reference Quantity) × Nutrient Value`

Meal total = sum of contributions after unit conversion and validated factors:

- edible portion
- cooking yield
- nutrient retention

## Status semantics

| Status | Meaning |
|--------|---------|
| VERIFIED | Source nutrition verified |
| ESTIMATED | Present but not fully verified |
| INCOMPLETE | Partial / unusable conversion or reference |
| UNKNOWN | Cannot compute |

**Missing nutritional information is never interpreted as zero.**
