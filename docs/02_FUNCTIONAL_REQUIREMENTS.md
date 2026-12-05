# Functional Requirements

| ID | Requirement |
|----|-------------|
| FR-AUTH-01 | Users authenticate via secure login; JWT access/refresh supported |
| FR-AUTH-02 | RBAC with roles: admin, physician, dietitian, nurse, kitchen, auditor |
| FR-PAT-01 | Create/update patients with clinical demographic and ward fields |
| FR-PAT-02 | Maintain medical conditions, history, preferences, feeding restrictions |
| FR-ALG-01 | Record allergies with severity, reaction, verification status |
| FR-ALG-02 | Support suspected/confirmed/unverified/ruled_out/inactive |
| FR-ALG-03 | Distinguish known allergies, NKA, unknown, incomplete |
| FR-ALG-04 | Allergy profile state machine with audit |
| FR-ING-01 | Dynamically register ingredients without code changes |
| FR-ING-02 | Synonyms, compositions, allergen components, relationships |
| FR-ING-03 | Normalization pipeline with human confirmation for ambiguous matches |
| FR-ING-04 | Validated relationship graph with cycle detection and max depth |
| FR-MEAL-01 | Versioned meals/recipes with quantities and prep methods |
| FR-MEAL-02 | Cross-contact declarations stored per meal version |
| FR-MEAL-03 | Material recipe change invalidates prior verification |
| FR-VER-01 | Deterministic multi-stage verification pipeline |
| FR-VER-02 | Conflict types including direct, component, derivative, cross-contact, unknown, incomplete |
| FR-VER-03 | SAFE/WARNING/UNSAFE with full explanations and traces |
| FR-VER-04 | Technical failure never yields SAFE |
| FR-RULE-01 | Configurable medical condition rules |
| FR-RULE-02 | Therapeutic diet constraints via restricted expression interpreter |
| FR-NUT-01 | Nutrient contribution = (qty/ref) × value with unit conversion |
| FR-NUT-02 | Missing nutrition marked incomplete/unknown, not zero |
| FR-PLAN-01 | Dietitian generates daily/weekly plans; physician approves |
| FR-REC-01 | Alternative meals ranked under hard safety constraints |
| FR-OPS-01 | Prep/delivery/consumption state machines |
| FR-TRK-01 | Compare actual intake to clinician-approved targets |
| FR-ALT-01 | Adverse reaction reports escalate clinically |
| FR-AUD-01 | Audit every sensitive clinical state transition |
