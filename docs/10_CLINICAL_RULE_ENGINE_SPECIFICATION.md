# Clinical Rule Engine Specification

## Design

Rules and therapeutic diet constraints are stored in PostgreSQL as versioned JSON expressions.

Interpreter supports only:

`AND`, `OR`, `NOT`, `EQ`, `NEQ`, `GT`, `GTE`, `LT`, `LTE`, `BETWEEN`, `IN`, `NOT_IN`

Typed operands via `{"var": "path.to.value"}` or literals.

**Never execute arbitrary stored Python.**

## Individualization

Patients with the same condition do not automatically share identical diets.
Physician/dietitian prescribed individualized restrictions are evaluated explicitly.
