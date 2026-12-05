<div align="center">

# AllergyTray

**Is this exact meal safe for this exact patient?**
A hospital meal-safety system that checks every tray against the patient's verified allergies, prescribed diet and nutrition targets before it leaves the kitchen.

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-5.1-092E20?logo=django&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-service-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Tests](https://img.shields.io/badge/tests-97%20passing-brightgreen)

<!-- Replace YOUR-LINKEDIN-PROFILE-URL below with your LinkedIn profile link -->
[![Connect on LinkedIn](https://img.shields.io/badge/Connect%20on-LinkedIn-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/md-mehedi-hasan-635630348/)

</div>

![AllergyTray flags a peanut hidden two steps deep in a satay sauce](docs/screenshots/check_unsafe.png)

---

## Why we built it

A hospital meal looks simple, but three safety-critical jobs meet on one tray: keep the patient away from foods they are allergic to, deliver the diet a doctor prescribed, and know how much the patient actually ate. A mistake at any hand-off, from diet entry to the kitchen to the ward, can reach the patient.

The numbers are not small. One study of electronic food-service systems found errors in **69 of 906 meals (8%)**, and **97% of those were critical**. Errors were highest at ward delivery (53%). Another study traced **about 70%** of critical errors to manual diet-entry tasks.

Digital tools do not fix this on their own, because the data they rely on is unreliable exactly where safety depends on it. When we analysed public food datasets for this project we found:

| What we checked | What we found |
|---|---|
| Recipes labelled "does not contain" an allergen | **25.2%** still had an allergen-bearing ingredient |
| Packaged-food records | **33.3%** had no allergen field at all |
| USDA SR Legacy energy values | **36.5%** looked like kilojoules stored as kilocalories |
| Fuzzy name matches at a 90% score | **20 of 110** changed what the ingredient actually was |

A system that trusts this data gives a false sense of safety. AllergyTray is built to not trust it.

## The problem

We want one question answered the same way every time, with a reason a cook and a doctor can both read:

> *Is this exact meal, with these ingredients, quantities and preparation, acceptable for this specific patient under their current verified restrictions?*

Today that answer is often missing, for six reasons:

1. **Hidden allergens are missed.** Labels are wrong and ingredient names are ambiguous. Peanut can hide inside a sauce inside a dish.
2. **Missing data is read as "safe" or as zero.** An empty allergy list is treated as "no allergies", and a missing sodium value as 0 mg.
3. **Diet and nutrition limits are not checked per patient, per meal.**
4. **Hand-offs have no enforced checks.** Nothing stops a step from being skipped.
5. **Plans and substitutes are not safety-constrained** and have no doctor-approval trail.
6. **What the patient ate is not tracked**, and possible reactions are not escalated.

## Who it is for

| Role | What they do in AllergyTray |
|---|---|
| **Physicians** | Verify allergy records, approve diet plans, respond to critical alerts |
| **Dietitians** | Build recipes, check meals, generate and submit diet plans |
| **Kitchen staff** | Run the safety recheck, cook, do the final check, send the tray |
| **Nurses** | Deliver meals, record how much was eaten, report symptoms |
| **Administrators** | Maintain ingredients, links between ingredients, diet rules and users |
| **Auditors** | Read reports, every state change and every sensitive action |

Patients benefit through safer meals and earlier warning of low intake or possible reactions.

## Our solution

AllergyTray is a web-based decision-support system with **no machine learning in any safety decision**. Every verdict comes from deterministic algorithms, versioned rules and data stored in the database, so the same input always gives the same answer and the reason is always shown.

- **Twelve-stage verification pipeline.** Each meal check runs the same twelve stages and ends in one of three answers: **Safe**, **Warning** (a person must review) or **Unsafe** (cannot be served or approved). Unsafe always wins over Warning, and Warning over Safe.
- **Ingredient graph.** Ingredients are linked ("satay sauce *contains* peanut butter, which is *derived from* peanut"). A bounded breadth-first search follows the links, so hidden allergens are found. Only clinician-validated links can produce a definite conflict.
- **Missing is never zero, and empty is never "none".** A completeness gate means a meal can only be Safe if every required fact is known and verified. If the check itself fails, the result is "Not verified", never Safe.
- **Diet rules in plain conditions.** Low-sodium, renal, diabetic and texture rules are stored as versioned rules with three-valued logic (true, false, unknown), so an unknown value can't pass a rule by accident.
- **Five enforced workflows.** Allergy profiles, meals, verification runs, diet plans and meal orders each follow a state machine checked on the server, with role permissions, row locking and full history.
- **Safe-by-construction diet plans.** An OR-Tools CP-SAT model builds daily plans from meals already checked safe, keeps energy and sodium inside prescribed limits, and needs a physician's approval before use.
- **Safer alternatives.** When a meal is flagged, the system suggests replacements, each checked for that patient first and ranked by how close their nutrition is.
- **Intake tracking and escalation.** Nurses record what was eaten. Low intake raises an alert. A reported symptom creates an adverse-reaction report and a critical alert straight away.

> Decision support only. Tested with synthetic data. Not clinically validated.

## Screenshots

| | |
|---|---|
| ![Home](docs/screenshots/home.png) **Home:** what needs attention today | ![Diet plans](docs/screenshots/plans.png) **Diet plans:** generated, sent, approved |
| ![Kitchen](docs/screenshots/kitchen.png) **Kitchen:** every step is a checked transition | ![Ward](docs/screenshots/ward.png) **Ward:** intake against targets |
| ![Reports](docs/screenshots/reports.png) **Reports and audit** | ![Sign in](docs/screenshots/login.png) **Sign in** with one-click demo accounts |

## Tech stack

Python 3.12 · Django 5 and Django REST Framework (JWT) · FastAPI and Pydantic verification service · PostgreSQL 16 (SQLite for quick local runs) · Google OR-Tools CP-SAT · RapidFuzz (candidate suggestions only, never proof) · Tailwind CSS · vanilla JavaScript · Chart.js · pytest · Docker · Render

---

## 1. Run it on your computer (about 5 minutes)

You need **Python 3.11 or 3.12** (3.13 also works). No database server is needed in this mode: it uses SQLite
and runs the verification engine inside Django.

**Windows:** double-click `run_local.bat`, or in Command Prompt:

```bat
cd allergytray
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements\base.txt
set DJANGO_SETTINGS_MODULE=config.settings.local
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

**macOS / Linux:** run `./run_local.sh`, or:

```bash
cd allergytray
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements/base.txt
export DJANGO_SETTINGS_MODULE=config.settings.local
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Open <http://127.0.0.1:8000> and sign in. To start again from clean demo data: `python manage.py seed_demo --reset`.

### Demo accounts

All passwords are `Demo@12345`. The sign-in page has one-click buttons for each.

| Role | Email | What to show |
|---|---|---|
| Physician | physician@demo.hospital | Approve Rahim's diet plan, verify Tahmina's allergy profile, alerts |
| Dietitian | dietitian@demo.hospital | Check meals, create a meal, generate a diet plan and send it |
| Nurse | nurse@demo.hospital | Ward and intake: record what was eaten, report a symptom |
| Kitchen staff | kitchen@demo.hospital | Kitchen orders: safety recheck, cook, final check, deliver |
| Administrator | admin@demo.hospital | Ingredients, rules, users, Django admin at `/admin/` |
| Auditor | auditor@demo.hospital | Reports and the audit log |

---

## 2. Run the full architecture with Docker (PostgreSQL + FastAPI service)

```bash
docker compose up --build
```

This starts PostgreSQL 16, Redis, the Django web app (port 8000), the separate FastAPI verification service
(port 8001, docs at `/docs`), a Celery worker and Nginx (port 8080). Django calls the FastAPI service over HTTP
(`VERIFICATION_MODE=http`). Demo data are loaded on start.

## 3. Put it online (Render, free)

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/Md-Mehedi-Hasan-Dev/allergytray)

The repository includes `render.yaml`, which creates a free PostgreSQL database and one web service. Click the button above, or:

1. Push this folder to a GitHub repository.
2. On <https://render.com>, choose **New > Blueprint** and pick the repository.
3. Click **Apply**. The first build takes about 5 to 8 minutes. Demo data load automatically on first start.

Online, the verification engine runs inside the web service (`VERIFICATION_MODE=inprocess`) so one free service is
enough. It is the same engine module that the FastAPI service wraps. Free Render services sleep after 15 minutes
without traffic, so open the site a minute before you present.

---

## 4. A five-minute demo script

1. **Dietitian → Check a meal.** Patient *Rahim Uddin* (confirmed peanut allergy), meal *Chicken satay with rice*.
   Result **UNSAFE**: the engine follows *Satay sauce → contains → Peanut butter → derived from → Peanut*, two hops
   through validated links. Click **Suggest safer alternatives**: only meals checked safe for Rahim are listed.
2. Same patient, *Baked salmon with potato*: **WARNING**, because the kitchen declared a fryer shared with peanut
   products. A warning is not an approval.
3. Patient *Sabbir Ahmed* (allergy status Unknown, profile not verified), any meal: never **SAFE**. An empty
   allergy list is not "no allergies".
4. *Spiced chicken with rice* for anyone: **WARNING**, because the spice blend has no verified composition and
   no nutrition values (missing is never treated as zero).
5. **Physician → Plan approvals.** Open Rahim's low-sodium plan (built with OR-Tools CP-SAT from safe meals only,
   daily energy and sodium inside the prescribed limits) and approve it. Approval re-checks every meal first.
6. **Kitchen → Kitchen orders.** Load orders from active plans, then *Run safety recheck → Start cooking → Mark
   cooked → Final check → Delivered*. Each step is a backend state-machine transition; a substitution sends the
   order back to the safety recheck.
7. **Nurse → Ward and intake.** Record a delivered meal as partly eaten. Add a symptom: an adverse-reaction report
   and a critical alert are created, and no substitute meal is suggested automatically.
8. **Reports and audit.** Verdict counts, why meals were flagged, every state change and every sensitive action.

---

## 5. Where each part of the report lives

| Report section | Code |
|---|---|
| Twelve-stage verification pipeline (Fig. 24, Alg. 2) | `verification_service/engine/orchestrator.py`, one module per stage |
| Allergenic closure, bounded BFS with cycle guard (Alg. 1) | `verification_service/engine/graph.py`, `apps/ingredients/graph.py` |
| Ingredient normalisation cascade (Fig. 25) | `verification_service/engine/ingredient_normalizer.py`, `apps/ingredients/normalization.py` |
| Classification UNSAFE > WARNING > SAFE with completeness gate (Eq. 1) | `verification_service/engine/classification_engine.py` |
| Three-valued (Kleene) rule language | `verification_service/engine/rules.py` |
| Nutrition with status, never zero-filled; Atwater and plausibility gate (Eq. 2–3) | `apps/nutrition/calculations.py`, `apps/nutrition/quality.py` |
| Five state machines with role checks, row locks, history (Alg. 3) | `apps/common/state_machine.py`, `apps/*/state_machines.py` |
| CP-SAT diet planner (Eq. 4–7) | `apps/diet_planning/optimizer.py` |
| Alternative-meal ranking (Eq. 8) | `apps/recommendations/engine.py` |
| Intake from consumed fractions, alerts (Eq. 9) | `apps/tracking/summary.py`, `apps/tracking/views.py` |
| REST API `/api/v1/` (JWT) and OpenAPI docs | `/api/docs/` |
| Web pages (HTML, Tailwind CSS, vanilla JS, Chart.js) | `templates/`, `static/js/`, `frontend/` |

Stack: Python, Django 5 + Django REST Framework, FastAPI + Pydantic, PostgreSQL 16 (SQLite for quick local runs),
OR-Tools CP-SAT, RapidFuzz (candidate suggestions only), Tailwind CSS, Chart.js, pytest.

## 6. Tests

```bash
pip install -r requirements/dev.txt
pytest -o addopts=""                         # 97 tests: engine, rules, graph, state machines, API and role checks
python -m verification_service.evaluation    # false-safe rate on the 40-case allergy matrix (result: 0)
```

## 7. Changing the styles

The compiled stylesheet `static/css/app.css` is committed, so nothing needs building to run the app. To change it:

```bash
cd frontend && npm install -D tailwindcss@3.4.17
npx tailwindcss -c tailwind.config.js -i tailwind.input.css -o ../static/css/app.css --minify
```

---

## Team

Design Project I, Department of Computer Science and Engineering, University of Liberal Arts Bangladesh.
Supervisor: Md Al Amin Sheikh, Ph.D., Assistant Professor.

- Md. Mehedi Hasan
- Md. Shajalal Bhubon
- Md. Nahidul Islam
- Sm Mahmudul Hasan
- Ajoad Abdullah

## License

Released under the [MIT License](LICENSE).
