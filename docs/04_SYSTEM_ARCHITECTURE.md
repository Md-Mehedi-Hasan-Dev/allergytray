# System Architecture Document

## 1. Overview

Modular monolithic **Django** application (clinical workflows, CRUD, approvals, audit) plus independently deployable **FastAPI verification service** (deterministic safety pipeline). **PostgreSQL** is the single source of truth. **Redis/Celery** handle async jobs (notifications, re-verification batches, report aggregation).

```mermaid
flowchart TB
  UI[HTML / Tailwind / Vanilla JS]
  DJ[Django + DRF API]
  FA[FastAPI Verification Service]
  PG[(PostgreSQL)]
  RD[(Redis)]
  CW[Celery Worker]

  UI -->|Fetch API /api/v1| DJ
  DJ -->|HTTP verify| FA
  DJ --> PG
  FA --> PG
  DJ --> RD
  CW --> RD
  CW --> PG
  CW -->|recheck| FA
```

## 2. Responsibility Split

| Concern | Owner |
|---------|-------|
| Auth, users, RBAC | Django |
| Patients, allergies, ingredients, meals | Django |
| Diet plans, approvals, tracking | Django |
| Audit logs, state transition persistence | Django |
| Ingredient normalization / composition resolution | FastAPI engine |
| Allergy / cross-contact / medical / therapeutic / nutrition eval | FastAPI engine |
| Conflict resolution, classification, explanations | FastAPI engine |

## 3. Verification Pipeline

```mermaid
flowchart TD
  A[Patient Profile Retrieval] --> B[Meal and Recipe Retrieval]
  B --> C[Ingredient Normalization]
  C --> D[Ingredient Composition Resolution]
  D --> E[Allergy Conflict Detection]
  E --> F[Cross-Contact Evaluation]
  F --> G[Medical Condition Evaluation]
  G --> H[Therapeutic Diet Evaluation]
  H --> I[Nutritional Evaluation]
  I --> J[Rule Conflict Resolution]
  J --> K[Safety Classification]
  K --> L[Explanation Generation]
  L --> M[Verification Report]
```

## 4. Classification Precedence

`UNSAFE > WARNING > SAFE`

Technical failure → `FAILED` / never `SAFE`.

## 5. Conflict Resolution Precedence

1. Confirmed critical allergy conflicts
2. Confirmed direct allergy conflicts
3. Confirmed allergenic component conflicts
4. Significant cross-contact conflicts
5. Explicit physician-prescribed contraindications
6. Therapeutic diet violations
7. Nutritional target deviations
8. Incomplete or uncertain information

## 6. State Machines (summary)

See dedicated diagrams in `12_STATE_MACHINE_DIAGRAMS.md`.

- Allergy profile, Meal, Verification, Diet plan, Meal operations

## 7. Deployment Topology

Docker Compose: `db`, `redis`, `web` (Django), `verification` (FastAPI), `celery`, `nginx` (optional).

## 8. Explicit Non-Architecture

No ML training pipeline, model registry, feature store, or AI inference service.
