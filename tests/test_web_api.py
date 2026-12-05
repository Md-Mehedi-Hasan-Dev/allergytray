"""End-to-end API checks on the full demo data set (seed_demo): the screens' endpoints, role checks and the safety rules they rely on."""
import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.diet_planning.models import DietPlan
from apps.meals.models import Meal
from apps.patients.models import Patient

PASSWORD = "Demo@12345"


@pytest.fixture
def demo(db):
    call_command("seed_demo", verbosity=0)


def client_for(role):
    c = APIClient()
    r = c.post("/api/v1/auth/login/", {"email": f"{role}@demo.hospital", "password": PASSWORD}, format="json")
    assert r.status_code == 200, r.content
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['data']['access']}")
    return c


@pytest.mark.django_db
def test_pages_and_overview(demo):
    c = client_for("physician")
    for path in ["/home/", "/patients/", "/check/", "/plans/", "/kitchen/", "/ward/", "/reports/", "/login/"]:
        assert APIClient().get(path).status_code == 200
    o = c.get("/api/v1/overview/").json()["data"]
    assert o["patients"] == 6 and o["meals"] >= 17
    assert c.get("/api/v1/reports/summary/").json()["data"]["runs"] > 0
    assert c.get("/api/v1/audit-logs/").status_code == 200
    assert c.get("/api/v1/transitions/").json()["data"]


@pytest.mark.django_db
def test_unauthenticated_is_rejected(demo):
    assert APIClient().get("/api/v1/patients/").status_code == 401


@pytest.mark.django_db
def test_peanut_allergy_two_hop_conflict_is_unsafe(demo):
    c = client_for("dietitian")
    rahim = Patient.objects.get(hospital_registration_number="MRN-0001")
    satay = Meal.objects.get(name="Chicken satay with rice")
    r = c.post("/api/v1/verification/check/", {"patient_id": str(rahim.id), "meal_id": str(satay.id)}, format="json").json()["data"]
    assert r["classification"] == "UNSAFE"
    assert any(f["rule_id"] == "ALG-REL-01" for f in r["report"]["findings"])
    # the same meal for a patient without that allergy is not UNSAFE
    karim = Patient.objects.get(hospital_registration_number="MRN-0003")
    r2 = c.post("/api/v1/verification/check/", {"patient_id": str(karim.id), "meal_id": str(satay.id)}, format="json").json()["data"]
    assert r2["classification"] != "UNSAFE"


@pytest.mark.django_db
def test_unverified_profile_never_safe(demo):
    c = client_for("dietitian")
    sabbir = Patient.objects.get(hospital_registration_number="MRN-0005")    # allergy status unknown, profile DRAFT
    for meal in Meal.objects.filter(name__in=["Fresh apple", "Rice congee with chicken"]):
        r = c.post("/api/v1/verification/check/", {"patient_id": str(sabbir.id), "meal_id": str(meal.id)}, format="json").json()["data"]
        assert r["classification"] != "SAFE"


@pytest.mark.django_db
def test_unsafe_meal_cannot_be_approved(demo):
    c = client_for("dietitian")
    rahim = Patient.objects.get(hospital_registration_number="MRN-0001")
    satay = Meal.objects.get(name="Chicken satay with rice")
    c.post("/api/v1/verification/check/", {"patient_id": str(rahim.id), "meal_id": str(satay.id)}, format="json")
    r = c.post(f"/api/v1/meals/{satay.id}/decision/", {"decision": "approve", "reason": "try"}, format="json")
    assert r.status_code == 409
    assert c.post(f"/api/v1/meals/{satay.id}/decision/", {"decision": "reject", "reason": "peanut"}, format="json").status_code == 200


@pytest.mark.django_db
def test_only_physician_approves_plan(demo):
    plan = DietPlan.objects.get(status="SUBMITTED_FOR_DOCTOR")
    for role in ("dietitian", "nurse", "kitchen", "admin"):
        assert client_for(role).post(f"/api/v1/diet-plans/{plan.id}/approve/", {}, format="json").status_code == 403
    r = client_for("physician").post(f"/api/v1/diet-plans/{plan.id}/approve/", {"notes": "ok", "acknowledge_warnings": True}, format="json")
    assert r.status_code == 200, r.content
    assert r.json()["data"]["status"] == "ACTIVE"


@pytest.mark.django_db
def test_generated_plans_respect_hard_limits_and_have_no_unsafe_meal(demo):
    for plan in DietPlan.objects.exclude(status="DRAFT"):
        version = plan.versions.get(is_current=True)
        assert not version.meals.filter(verification_classification__in=["UNSAFE", "FAILED"]).exists()
        limits = version.snapshot.get("hard_limits", {})
        for day, totals in version.nutrition_totals.items():
            for code, lim in limits.items():
                v = totals.get(code)
                if v is None:
                    continue
                if lim.get("min") is not None:
                    assert v >= lim["min"] - 0.5
                if lim.get("max") is not None:
                    assert v <= lim["max"] + 0.5


@pytest.mark.django_db
def test_reported_symptom_escalates(demo):
    c = client_for("nurse")
    fatema = Patient.objects.get(hospital_registration_number="MRN-0002")
    apple = Meal.objects.get(name="Fresh apple")
    r = c.post("/api/v1/tracking/consumption/", {"patient_id": str(fatema.id), "meal_id": str(apple.id), "status": "consumed",
                                                "reported_symptoms": "lip swelling"}, format="json")
    assert r.status_code == 201 and r.json()["data"]["escalated"] is True
    alerts = c.get(f"/api/v1/alerts/?patient={fatema.id}&alert_type=adverse_reaction").json()["data"]
    assert alerts and alerts[0]["severity"] == "critical"


@pytest.mark.django_db
def test_cross_contact_review_reopens_verification(demo):
    c = client_for("dietitian")
    meal = Meal.objects.get(name="Fresh apple")
    r = c.post(f"/api/v1/meals/{meal.id}/cross-contact/", {"declarations": []}, format="json")
    assert r.status_code == 200
    meal.refresh_from_db()
    assert meal.status == "READY_FOR_VERIFICATION"


@pytest.mark.django_db
def test_only_clinicians_write_recipes_and_rules(demo):
    for role, expected in [("nurse", 403), ("kitchen", 403), ("auditor", 403)]:
        c = client_for(role)
        assert c.post("/api/v1/meals/", {"name": "x", "category": "lunch"}, format="json").status_code == expected
        assert c.post("/api/v1/clinical-rules/", {}, format="json").status_code == expected
    assert client_for("dietitian").post("/api/v1/meals/", {"name": "Test khichuri", "category": "lunch"}, format="json").status_code == 201
