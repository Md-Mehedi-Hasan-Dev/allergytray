# Software Requirements Specification (SRS)

## 1. Purpose

Hospital-grade Patient Allergy Management, Meal Safety Verification, and Diet & Nutrition Planning System that evaluates meals against **patient-specific** verified clinical restrictions using deterministic algorithms only.

## 2. Scope

In scope:
- Patient dietary profiles and allergy management
- Dynamic ingredient / allergen registry
- Ingredient-level meal safety verification
- Medical condition and therapeutic diet rule evaluation
- Nutrition calculation and monitoring
- Doctor-verified dietary planning
- Alternative meal recommendations (constraint optimization)
- Kitchen preparation / delivery / consumption tracking
- Explainable safety results and audit trails
- Explicit workflow state machines

Out of scope:
- Machine learning, deep learning, NLP classifiers, embeddings
- External AI APIs for clinical decisions
- Autonomous clinical prescribing without physician authorization

## 3. Stakeholders

| Role | Responsibilities |
|------|------------------|
| Physician | Verify allergies, approve/reject diet plans |
| Dietitian | Build plans, adjust portions, submit for approval |
| Nurse / Ward staff | Record consumption, report symptoms |
| Kitchen staff | Prepare/deliver meals per verified recipe version |
| Administrator | Users, roles, ingredients, clinical rules |
| Patient (indirect) | Safety and nutrition outcomes |

## 4. Functional Requirements (summary)

See `02_FUNCTIONAL_REQUIREMENTS.md` for FR IDs.

Core capabilities:
1. Register and verify patient allergies with status (suspected/confirmed/unverified/ruled out/inactive).
2. Distinguish known allergies, NKA, unknown, and incomplete allergy documentation.
3. Register arbitrary ingredients dynamically without code changes.
4. Normalize ingredients with exact/synonym/fuzzy match; fuzzy never establishes allergenic equivalence.
5. Traverse validated ingredient relationship graphs (DFS/BFS/recursive CTEs).
6. Verify meals using actual ingredients, quantities, composition, and preparation data.
7. Classify SAFE / WARNING / UNSAFE with precedence UNSAFE > WARNING > SAFE.
8. Never classify technical failure or missing critical data as SAFE.
9. Evaluate configurable medical condition and therapeutic diet rules.
10. Calculate nutrition from ingredient quantities; missing ≠ zero.
11. Optimize meal plans with OR-Tools under hard clinical constraints.
12. Track meal lifecycle and consumption vs targets.
13. Enforce RBAC, object-level permissions, and audit logging.

## 5. Non-Functional Requirements (summary)

See `03_NON_FUNCTIONAL_REQUIREMENTS.md`.

- Correctness and explainability over automation convenience
- Reproducible deterministic decisions
- PostgreSQL as source of truth
- Modular monolith Django + independently deployable FastAPI verification service
- Concurrent-safe state transitions with row locking
- Clinical expert review required before production clinical use

## 6. Assumptions & Constraints

- Python 3.12+, Django, DRF, FastAPI, PostgreSQL, Redis, Celery
- Frontend: HTML5, Tailwind CSS, vanilla JS, Chart.js
- No ML libraries (TensorFlow, PyTorch, scikit-learn, XGBoost, etc.)
- Clinical thresholds are hospital-configurable and clinician-approved

## 7. Acceptance

System meets criteria in master prompt §23 and `IMPLEMENTATION_CHECKLIST.md`.
