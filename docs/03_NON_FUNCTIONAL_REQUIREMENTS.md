# Non-Functional Requirements

| ID | Category | Requirement |
|----|----------|-------------|
| NFR-SEC-01 | Security | Password hashing (Argon2), CSRF/XSS/SQLi protections, RBAC |
| NFR-SEC-02 | Security | Object-level permissions on patients and clinical records |
| NFR-SEC-03 | Security | Rate limiting on auth and verification endpoints |
| NFR-AUD-01 | Audit | Immutable audit log entries for clinical transitions |
| NFR-REL-01 | Reliability | DB transactions + row locks for concurrent state updates |
| NFR-DET-01 | Determinism | Same inputs + same verified data → same safety classification |
| NFR-EXP-01 | Explainability | Every verification stores stage traces and findings |
| NFR-PERF-01 | Performance | Verification p95 < 2s for typical meal recipes in lab environment |
| NFR-AVL-01 | Availability | Health checks for Django, FastAPI, Postgres, Redis |
| NFR-MAIN-01 | Maintainability | Modular apps; independently testable verification engine |
| NFR-COMP-01 | Compliance posture | Clinical expert review required before go-live |
| NFR-ML-01 | Constraint | Zero ML/DL dependencies or services |
