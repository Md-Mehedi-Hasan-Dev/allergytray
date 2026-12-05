# Ingredient Ontology Specification

## Principles

- No hardcoded ingredient catalog in Python.
- All ingredients are dynamically registerable.
- Similar names are never automatically identical.
- Fuzzy similarity never establishes allergenic equivalence.
- Only clinically validated relationships may create definitive allergy conflicts.

## Entities

- `ingredients`
- `ingredient_synonyms`
- `ingredient_relationships`
- `ingredient_compositions`
- `ingredient_allergen_components`
- `ingredient_sources`
- `ingredient_verification_records`

## Relationship types

- derived_from
- contains
- may_contain
- shared_manufacturing_equipment
- possible_cross_contact
- confirmed_allergenic_component

## Traversal

- DFS / BFS in application code
- PostgreSQL recursive CTEs
- Cycle detection
- Configurable max depth
