"""Load a complete, realistic demo data set (synthetic patients - no real data).

    python manage.py seed_demo            # adds the demo data (skips if already present)
    python manage.py seed_demo --reset    # wipes the database content first, then reloads
Logins: <role>@demo.hospital  /  Demo@12345   (physician, dietitian, nurse, kitchen, admin, auditor)
"""
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Department, Role, User, UserRole
from apps.accounts.utils import ctx_for
from apps.allergies.models import PatientAllergy
from apps.clinical_rules.models import MedicalConditionRule
from apps.common.state_machine import TransitionContext
from apps.diet_planning.models import DietPlan
from apps.diet_planning.services import approve_plan, generate_diet_plan
from apps.diet_planning.state_machines import DietPlanStateMachine
from apps.ingredients.models import Ingredient, IngredientAllergenComponent, IngredientRelationship, IngredientSynonym
from apps.ingredients.normalization import normalize_ingredient_text
from apps.meal_operations.models import MealOrder
from apps.meal_operations.services import advance_order
from apps.meals.models import CrossContactDeclaration, Meal, MealVersion, Recipe, RecipeIngredient
from apps.nutrition.models import IngredientNutrition, Nutrient
from apps.patients.models import Patient, PatientDietaryRestriction, PatientMedicalCondition, PatientNutritionTarget, PatientPreference
from apps.patients.services import after_profile_change
from apps.therapeutic_diets.models import PatientTherapeuticDiet, TherapeuticDiet, TherapeuticDietConstraint
from apps.tracking.models import AdverseReactionReport, ClinicalAlert, MealConsumptionRecord
from apps.verification.services import run_meal_verification

PASSWORD = "Demo@12345"
SYSTEM = TransitionContext(actor_id=None, actor_role="system", actor_roles=("system",), reason="demo data")

# name: (kcal, protein, carb, fat, sodium_mg) per 100 g - typical food-composition values (USDA-style), entered as VERIFIED demo data
FOODS = {
    "Basmati rice (cooked)": (130, 2.7, 28, 0.3, 1), "Chicken breast (cooked)": (165, 31, 0, 3.6, 74), "Masoor dal (cooked)": (116, 9, 20, 0.4, 2),
    "Rolled oats": (389, 16.9, 66, 6.9, 2), "Banana": (89, 1.1, 23, 0.3, 1), "Apple": (52, 0.3, 14, 0.2, 1), "Broccoli": (34, 2.8, 7, 0.4, 33),
    "Potato (boiled)": (87, 1.9, 20, 0.1, 6), "Olive oil": (884, 0, 0, 100, 2), "Egg (boiled)": (155, 13, 1.1, 11, 124), "Spinach": (23, 2.9, 3.6, 0.4, 79),
    "Tomato": (18, 0.9, 3.9, 0.2, 5), "Pumpkin": (26, 1, 6.5, 0.1, 1), "Wheat bread": (265, 9, 49, 3.2, 491), "Peanut": (567, 26, 16, 49, 18),
    "Peanut butter": (588, 25, 20, 50, 17), "Satay sauce": (180, 5, 12, 13, 500), "Soy sauce": (53, 8, 5, 0.6, 5493), "Tofu": (76, 8, 1.9, 4.8, 7),
    "Whole milk": (61, 3.2, 4.8, 3.3, 43), "Plain yogurt": (61, 3.5, 4.7, 3.3, 46), "Paneer": (321, 21, 3.6, 25, 22), "Ghee": (876, 0.3, 0, 99.5, 2),
    "Butter": (717, 0.9, 0.1, 81, 11), "Almond": (579, 21, 22, 50, 1), "Salmon (cooked)": (206, 22, 0, 12, 61), "Wheat": (339, 13.7, 72, 2.5, 2),
    "Soybean": (446, 36, 30, 20, 2), "Pine nut": (673, 14, 13, 68, 2), "Parmesan": (431, 38, 4.1, 29, 1529), "Chutney (tamarind)": (110, 1, 27, 0.2, 400),
}
ALLERGEN_CLASSES = ["Peanut", "Tree nut", "Whole milk", "Egg (boiled)", "Wheat", "Soybean", "Fish", "Pine nut", "Almond"]


class Command(BaseCommand):
    help = "Load the demo data set"

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true")
        parser.add_argument("--if-empty", action="store_true")

    @transaction.atomic
    def handle(self, *args, **opts):
        if opts["reset"]:
            call_command("flush", "--no-input", verbosity=0)
        if User.objects.filter(email="physician@demo.hospital").exists():
            self.stdout.write("Demo data already present (use --reset to reload).")
            return
        call_command("seed_roles", verbosity=0)
        U = self.users()
        N = self.nutrients()
        I = self.ingredients(N)
        self.relationships(I, U)
        D = self.diets(U)
        M = self.meals(I, U)
        P = self.patients(I, D, U)
        self.verify_and_plan(P, M, U)
        self.stdout.write(self.style.SUCCESS("Demo data loaded. Log in as physician@demo.hospital / Demo@12345"))

    # ------------------------------------------------------------------ users
    def users(self):
        dep = Department.objects.get_or_create(code="NUTR", defaults={"name": "Clinical Nutrition"})[0]
        out = {}
        for role, first, last in [("physician", "Dr. Anisur", "Rahman"), ("dietitian", "Sadia", "Karim"), ("nurse", "Mitu", "Akter"),
                                  ("kitchen", "Jahid", "Hasan"), ("admin", "Admin", "User"), ("auditor", "Auditor", "Reviewer")]:
            u = User.objects.create_user(email=f"{role}@demo.hospital", username=f"{role}@demo.hospital", password=PASSWORD, first_name=first, last_name=last,
                                         is_clinical=role in {"physician", "dietitian", "nurse"})
            UserRole.objects.create(user=u, role=Role.objects.get(name=role))
            out[role] = u
        out["dep"] = dep
        return out

    def nutrients(self):
        return {c: Nutrient.objects.create(code=c, name=n, unit=u) for c, n, u in [
            ("energy_kcal", "Energy", "kcal"), ("protein_g", "Protein", "g"), ("carbohydrate_g", "Carbohydrate", "g"), ("fat_g", "Total fat", "g"), ("sodium_mg", "Sodium", "mg")]}

    # ------------------------------------------------------------ ingredients
    def mk(self, name, *, parent=None, info="documented_none", verified=True, category=""):
        return Ingredient.objects.create(canonical_name=name, normalized_name=normalize_ingredient_text(name), category=category, parent_ingredient=parent,
                                         allergen_info_status=info, verification_status="verified" if verified else "unverified")

    def ingredients(self, N):
        I = {}
        I["Tree nut"] = self.mk("Tree nut", category="allergen class", info="documented_none")
        I["Fish"] = self.mk("Fish", category="allergen class")
        for name in FOODS:
            parent = I["Tree nut"] if name in {"Almond", "Pine nut"} else None
            I[name] = self.mk(name, parent=parent, category="allergen" if name in ALLERGEN_CLASSES else "food")
        I["Salmon (cooked)"].parent_ingredient = I["Fish"]
        I["Salmon (cooked)"].save()
        I["Masala spice blend"] = self.mk("Masala spice blend", info="unknown", verified=False, category="spice")      # unverified on purpose
        for name, (kcal, pr, ch, fa, na) in FOODS.items():
            for code, v in zip(["energy_kcal", "protein_g", "carbohydrate_g", "fat_g", "sodium_mg"], [kcal, pr, ch, fa, na]):
                IngredientNutrition.objects.create(ingredient=I[name], nutrient=N[code], nutrient_value=Decimal(str(v)), reference_quantity=100, reference_unit="g",
                                                   verification_status="verified")
        for syn, tgt in [("milk", "Whole milk"), ("doodh", "Whole milk"), ("dairy", "Whole milk"), ("groundnut", "Peanut"), ("chicken", "Chicken breast (cooked)"),
                         ("murgi", "Chicken breast (cooked)"), ("dal", "Masoor dal (cooked)"), ("lentils", "Masoor dal (cooked)"), ("rice", "Basmati rice (cooked)"),
                         ("bhat", "Basmati rice (cooked)"), ("atta", "Wheat"), ("egg", "Egg (boiled)"), ("dim", "Egg (boiled)"), ("curd", "Plain yogurt"), ("doi", "Plain yogurt"),
                         ("oats", "Rolled oats"), ("bread", "Wheat bread"), ("potato", "Potato (boiled)"), ("alu", "Potato (boiled)"), ("shoyabin", "Soybean")]:
            IngredientSynonym.objects.create(ingredient=I[tgt], synonym=syn, normalized_synonym=normalize_ingredient_text(syn), language="bn" if syn in {"doodh", "murgi", "bhat", "dim", "doi", "alu", "shoyabin"} else "en")
        return I

    def relationships(self, I, U):
        def link(a, b, t="derived_from", valid=True):
            IngredientRelationship.objects.create(source_ingredient=I[a], target_ingredient=I[b], relationship_type=t, is_clinically_validated=valid,
                                                  creates_definitive_allergy_conflict=valid and t in {"contains", "derived_from", "is_a"},
                                                  approved_by=U["physician"] if valid else None, provenance="Demo data - validated by the clinical team" if valid else "Supplier note, not yet validated")
        link("Peanut butter", "Peanut")
        link("Satay sauce", "Peanut butter", "contains")                      # two hops to the peanut allergen
        link("Soy sauce", "Soybean", "contains"); link("Soy sauce", "Wheat", "contains"); link("Tofu", "Soybean")
        link("Plain yogurt", "Whole milk"); link("Paneer", "Whole milk"); link("Ghee", "Whole milk"); link("Butter", "Whole milk")
        link("Parmesan", "Whole milk"); link("Wheat bread", "Wheat", "contains")
        link("Chutney (tamarind)", "Peanut", "may_contain", valid=False)      # unvalidated "may contain" supplier note -> WARNING only

    # --------------------------------------------------------------- diets
    def diets(self, U):
        def diet(code, name, desc, constraints):
            d = TherapeuticDiet.objects.create(code=code, name=name, description=desc)
            for cname, scope, sev, expr in constraints:
                TherapeuticDietConstraint.objects.create(diet=d, name=cname, scope=scope, severity=sev, expression=expr)
            return d
        v = lambda c: {"var": f"nutrients.{c}.value"}
        D = {"LS": diet("LS", "Low sodium", "Sodium restriction for hypertension", [
            ("Sodium per meal <= 800 mg", "per_meal", "critical", {"op": "LTE", "args": [v("sodium_mg"), 800]}),
            ("Sodium per day <= 2000 mg", "daily", "critical", {"op": "LTE", "args": [v("sodium_mg"), 2000]})]),
             "DM": diet("DM", "Diabetic (carbohydrate controlled)", "Carbohydrate limit per meal", [
                 ("Carbohydrate per meal <= 90 g", "per_meal", "critical", {"op": "LTE", "args": [v("carbohydrate_g"), 90]})]),
             "GF": diet("GF", "Gluten-free", "No wheat-derived ingredient", [
                 ("No wheat in the meal", "per_meal", "critical", {"op": "NOT_IN", "args": ["wheat", {"var": "reachable_names"}]})]),
             "HP": diet("HP", "High protein", "Protein support", [
                 ("Protein per day >= 60 g", "daily", "warning", {"op": "GTE", "args": [v("protein_g"), 60]})])}
        MedicalConditionRule.objects.create(condition_code="HTN", condition_name="Hypertension", severity="warning", notes="Hospital rule: keep sodium per meal modest",
                                            expression={"op": "LTE", "args": [v("sodium_mg"), 1000]})
        return D

    # --------------------------------------------------------------- meals
    def meals(self, I, U):
        spec = [
            ("Oat porridge with banana", "breakfast", [("Rolled oats", 50), ("Banana", 80), ("Whole milk", 150)], "soft"),
            ("Vegetable omelette", "breakfast", [("Egg (boiled)", 100), ("Spinach", 40), ("Tomato", 40), ("Olive oil", 5)], ""),
            ("Banana and yogurt bowl", "breakfast", [("Banana", 100), ("Apple", 80), ("Plain yogurt", 100)], ""),
            ("Rice congee with chicken", "breakfast", [("Basmati rice (cooked)", 200), ("Chicken breast (cooked)", 40)], "pureed"),
            ("Chicken and rice plate", "lunch", [("Chicken breast (cooked)", 120), ("Basmati rice (cooked)", 180), ("Broccoli", 80), ("Olive oil", 5)], ""),
            ("Masoor dal with rice", "lunch", [("Masoor dal (cooked)", 150), ("Basmati rice (cooked)", 180), ("Spinach", 50), ("Ghee", 8)], ""),
            ("Baked salmon with potato", "lunch", [("Salmon (cooked)", 120), ("Potato (boiled)", 150), ("Broccoli", 80)], ""),
            ("Chicken satay with rice", "lunch", [("Chicken breast (cooked)", 100), ("Satay sauce", 50), ("Basmati rice (cooked)", 150)], ""),
            ("Chicken stir-fry with soy sauce", "lunch", [("Chicken breast (cooked)", 120), ("Basmati rice (cooked)", 150), ("Broccoli", 80), ("Soy sauce", 15)], ""),
            ("Tofu and pumpkin curry", "lunch", [("Tofu", 120), ("Pumpkin", 100), ("Spinach", 50), ("Basmati rice (cooked)", 150)], ""),
            ("Spiced chicken with rice", "lunch", [("Chicken breast (cooked)", 120), ("Basmati rice (cooked)", 150), ("Masala spice blend", 10)], ""),
            ("Grilled chicken with vegetables", "dinner", [("Chicken breast (cooked)", 130), ("Potato (boiled)", 120), ("Broccoli", 100)], ""),
            ("Pumpkin and dal soup with bread", "dinner", [("Pumpkin", 150), ("Masoor dal (cooked)", 100), ("Wheat bread", 60)], "soft"),
            ("Paneer and spinach with rice", "dinner", [("Paneer", 80), ("Spinach", 100), ("Basmati rice (cooked)", 150)], ""),
            ("Salmon with rice", "dinner", [("Salmon (cooked)", 130), ("Basmati rice (cooked)", 150), ("Broccoli", 60)], ""),
            ("Fresh apple", "morning_snack", [("Apple", 150)], ""), ("Banana", "afternoon_snack", [("Banana", 120)], ""),
        ]
        M = {}
        for name, cat, lines, texture in spec:
            m = Meal.objects.create(name=name, category=cat, status="READY_FOR_VERIFICATION", metadata={"texture": texture} if texture else {})
            v = MealVersion.objects.create(meal=m, version_number=1, is_current=True, serving_size="1 portion", cooking_method="Boiled / grilled",
                                           cross_contact_reviewed=True, cross_contact_reviewed_by=U["dietitian"], cross_contact_reviewed_at=timezone.now(), created_by=U["dietitian"])
            r = Recipe.objects.create(meal_version=v, name=f"{name} recipe")
            for i, (ing, g) in enumerate(lines):
                RecipeIngredient.objects.create(recipe=r, ingredient=I[ing], quantity=Decimal(g), unit="g", sort_order=i)
            M[name] = m
        # a verified shared-equipment declaration: the fish line shares a fryer with peanut products -> WARNING for peanut-allergic patients
        CrossContactDeclaration.objects.create(meal_version=M["Baked salmon with potato"].versions.first(), allergen_ingredient=I["Peanut"], risk_level="possible",
                                               shared_equipment=True, is_verified=True, declaration_text="Prepared on a line that also handles peanut products.")
        # spice blend without allergen information: the meal stays WARNING for everyone until the blend is documented
        return M

    # ------------------------------------------------------------ patients
    def patients(self, I, D, U):
        dep = U["dep"]

        def pat(reg, first, last, dob, sex, h, w, ward, bed, status, state):
            return Patient.objects.create(hospital_registration_number=reg, first_name=first, last_name=last, date_of_birth=dob, sex=sex, height_cm=Decimal(h),
                                          weight_kg=Decimal(w), department=dep, ward=ward, bed_number=bed, physician=U["physician"], assigned_dietitian=U["dietitian"],
                                          allergy_documentation_status=status, allergy_profile_state=state, allergy_profile_submitted_by=U["nurse"])

        def allergy(p, ing, status, sev, reaction):
            return PatientAllergy.objects.create(patient=p, ingredient=I[ing], original_recorded_name=ing, normalized_identity=normalize_ingredient_text(ing), severity=sev,
                                                 reaction_description=reaction, verification_status=status, recorded_date=date.today(),
                                                 verified_by=U["physician"] if status in {"confirmed", "ruled_out"} else None,
                                                 verified_at=timezone.now() if status in {"confirmed", "ruled_out"} else None)

        def target(p, code, unit, mn=None, mx=None, tv=None, approved=True):
            PatientNutritionTarget.objects.create(patient=p, nutrient_code=code, unit=unit, min_value=mn, max_value=mx, target_value=tv, period="daily",
                                                  approved_by=U["physician"] if approved else None)

        P = {}
        p = P["rahim"] = pat("MRN-0001", "Rahim", "Uddin", date(1967, 3, 14), "male", "168", "78", "Ward 3A", "12", "known_allergies", "VERIFIED")
        allergy(p, "Peanut", "confirmed", "critical", "Anaphylaxis (hospital record 2021)")
        allergy(p, "Tree nut", "suspected", "moderate", "Mouth itching after mixed nuts")
        PatientMedicalCondition.objects.create(patient=p, condition_code="HTN", condition_name="Hypertension", icd_code="I10", recorded_by=U["physician"])
        PatientTherapeuticDiet.objects.create(patient=p, diet=D["LS"], prescribed_by=U["physician"])
        target(p, "energy_kcal", "kcal", 1600, 2000, 1800); target(p, "protein_g", "g", None, None, 70); target(p, "sodium_mg", "mg", None, 2000)
        PatientPreference.objects.create(patient=p, preference_type="like", key="chicken")

        p = P["fatema"] = pat("MRN-0002", "Fatema", "Begum", date(1980, 7, 2), "female", "158", "71", "Ward 2B", "05", "no_known_allergy", "VERIFIED")
        PatientMedicalCondition.objects.create(patient=p, condition_code="T2D", condition_name="Type 2 diabetes mellitus", icd_code="E11", recorded_by=U["physician"])
        PatientTherapeuticDiet.objects.create(patient=p, diet=D["DM"], prescribed_by=U["physician"])
        target(p, "energy_kcal", "kcal", 1500, 1900, 1700); target(p, "carbohydrate_g", "g", None, 230, None); target(p, "protein_g", "g", 55, None, 65)
        PatientPreference.objects.create(patient=p, preference_type="dislike", key="broccoli")

        p = P["karim"] = pat("MRN-0003", "Karim", "Hossain", date(1955, 11, 21), "male", "171", "69", "Ward 3A", "08", "known_allergies", "VERIFIED")
        allergy(p, "Whole milk", "confirmed", "severe", "Vomiting and hives")
        target(p, "energy_kcal", "kcal", 1700, 2100, 1900)

        p = P["nusrat"] = pat("MRN-0004", "Nusrat", "Jahan", date(1996, 1, 9), "female", "160", "54", "Ward 1C", "02", "known_allergies", "VERIFIED")
        allergy(p, "Soybean", "confirmed", "moderate", "Wheeze")
        PatientTherapeuticDiet.objects.create(patient=p, diet=D["HP"], prescribed_by=U["physician"])
        target(p, "energy_kcal", "kcal", 1800, 2200, 2000); target(p, "protein_g", "g", 75, None, 85)

        p = P["sabbir"] = pat("MRN-0005", "Sabbir", "Ahmed", date(1951, 5, 30), "male", "165", "60", "Ward 4A", "11", "unknown", "DRAFT")
        PatientDietaryRestriction.objects.create(patient=p, restriction_type="texture", target_key="texture", operator="require", value={"allowed": ["pureed", "soft"]},
                                                 is_critical=True, prescribed_by=U["physician"], notes="Dysphagia: soft or pureed only")
        PatientMedicalCondition.objects.create(patient=p, condition_code="DYS", condition_name="Oropharyngeal dysphagia", recorded_by=U["physician"])
        target(p, "energy_kcal", "kcal", 1500, 1900, 1700); target(p, "protein_g", "g", 50, None, 60, approved=False)

        p = P["tahmina"] = pat("MRN-0006", "Tahmina", "Akter", date(1990, 9, 17), "female", "155", "58", "Ward 1C", "07", "known_allergies", "UNDER_REVIEW")
        allergy(p, "Fish", "suspected", "moderate", "Swelling of lips after fish curry (reported by patient)")
        target(p, "energy_kcal", "kcal", 1700, 2100, 1900)
        for pt in P.values():
            pt.bump_version()
            pt.save()
        return P

    # ---------------------------------------- run checks, plans, orders, intake
    def verify_and_plan(self, P, M, U):
        diet, phys, kitchen, nurse = U["dietitian"], U["physician"], U["kitchen"], U["nurse"]
        for pname, mname in [("rahim", "Chicken satay with rice"), ("rahim", "Chicken and rice plate"), ("rahim", "Chicken stir-fry with soy sauce"), ("rahim", "Baked salmon with potato"),
                             ("fatema", "Chicken and rice plate"), ("karim", "Masoor dal with rice"), ("karim", "Chicken and rice plate"), ("nusrat", "Tofu and pumpkin curry"),
                             ("sabbir", "Rice congee with chicken"), ("tahmina", "Baked salmon with potato"), ("fatema", "Spiced chicken with rice")]:
            run_meal_verification(patient=P[pname], meal=M[mname], requested_by=diet)
        start = date.today()
        # Plan 1: Fatema - fully approved and active (3 days)
        plan = DietPlan.objects.create(patient=P["fatema"], title="3-day diabetic plan", plan_type="weekly", start_date=start, end_date=start + timedelta(days=2), created_by=diet)
        generate_diet_plan(plan, diet)
        DietPlanStateMachine(plan).transition("SUBMITTED_FOR_DOCTOR", ctx_for(diet, "submitted"))
        approve_plan(plan, phys, notes="Reviewed with the patient's diabetic targets.")
        # Plan 2: Rahim - generated and waiting for the physician (demonstrates approval)
        plan2 = DietPlan.objects.create(patient=P["rahim"], title="Low-sodium plan (peanut allergy)", plan_type="weekly", start_date=start, end_date=start + timedelta(days=2), created_by=diet,
                                        dietitian_notes="Low-sodium diet applied; peanut allergy excluded.")
        generate_diet_plan(plan2, diet)
        DietPlanStateMachine(plan2).transition("SUBMITTED_FOR_DOCTOR", ctx_for(diet, "submitted"))
        # Plan 3: Karim - still in dietitian review
        plan3 = DietPlan.objects.create(patient=P["karim"], title="Milk-free plan", plan_type="weekly", start_date=start, end_date=start + timedelta(days=1), created_by=diet)
        generate_diet_plan(plan3, diet)
        # kitchen orders from Fatema's active plan for today
        version = plan.versions.filter(is_current=True).first()
        orders = []
        for row in version.meals.filter(service_date=start).select_related("meal", "meal_version"):
            orders.append(MealOrder.objects.create(patient=P["fatema"], meal=row.meal, diet_plan_meal=row, meal_version=row.meal_version, service_date=start,
                                                   verified_recipe_version=row.meal_version.version_number, notes=f"From plan: {plan.title}"))
        if orders:
            advance_order(orders[0], kitchen, "SAFETY_RECHECK", {})
        if len(orders) > 1:
            advance_order(orders[1], kitchen, "SAFETY_RECHECK", {})
            advance_order(orders[1], kitchen, "PREPARING", {})
        # intake history (staff-recorded, last 6 days) for every patient with a verified profile
        from apps.nutrition.calculations import calculate_meal_nutrition
        history = {
            "fatema": [(5, "Oat porridge with banana", 100), (5, "Chicken and rice plate", 90), (5, "Grilled chicken with vegetables", 80),
                       (4, "Vegetable omelette", 100), (4, "Masoor dal with rice", 70), (4, "Salmon with rice", 100),
                       (3, "Rice congee with chicken", 100), (3, "Baked salmon with potato", 60), (3, "Grilled chicken with vegetables", 100),
                       (2, "Rice congee with chicken", 100), (2, "Chicken and rice plate", 80), (2, "Fresh apple", 100), (2, "Salmon with rice", 90),
                       (1, "Vegetable omelette", 100), (1, "Baked salmon with potato", 60), (1, "Pumpkin and dal soup with bread", 100),
                       (0, "Oat porridge with banana", 100)],
            "rahim": [(4, "Vegetable omelette", 100), (4, "Chicken and rice plate", 100), (4, "Grilled chicken with vegetables", 100),
                      (3, "Oat porridge with banana", 100), (3, "Tofu and pumpkin curry", 80), (3, "Paneer and spinach with rice", 100),
                      (2, "Rice congee with chicken", 100), (2, "Chicken and rice plate", 100), (2, "Salmon with rice", 70),
                      (1, "Chicken stir-fry with soy sauce", 100), (1, "Chicken stir-fry with soy sauce", 100), (1, "Pumpkin and dal soup with bread", 100),
                      (0, "Oat porridge with banana", 100), (0, "Fresh apple", 100)],
            "karim": [(3, "Rice congee with chicken", 60), (3, "Chicken and rice plate", 50), (3, "Grilled chicken with vegetables", 40),
                      (2, "Rice congee with chicken", 40), (2, "Masoor dal with rice", 30), (2, "Salmon with rice", 40),
                      (1, "Banana", 50), (1, "Chicken and rice plate", 30), (0, "Rice congee with chicken", 50)],
            "nusrat": [(3, "Vegetable omelette", 100), (3, "Chicken and rice plate", 100), (3, "Salmon with rice", 100),
                       (2, "Banana and yogurt bowl", 100), (2, "Baked salmon with potato", 100), (2, "Grilled chicken with vegetables", 90),
                       (1, "Vegetable omelette", 100), (1, "Chicken and rice plate", 100), (0, "Banana and yogurt bowl", 100)],
        }
        slot_hours = {"breakfast": 8, "morning_snack": 11, "lunch": 13, "afternoon_snack": 16, "dinner": 20, "night_snack": 21}
        today_local = timezone.localdate()
        for pname, rows in history.items():
            for back, name, pct in rows:
                m = M[name]
                hour = slot_hours.get(m.category, 12)
                when = timezone.make_aware(datetime.combine(today_local - timedelta(days=back), time(hour, 15)))
                if when > timezone.now():
                    continue
                v = m.versions.filter(is_current=True).first()
                nut = calculate_meal_nutrition(v.recipe.ingredients.select_related("ingredient"))["nutrients"]
                MealConsumptionRecord.objects.create(patient=P[pname], meal=m, meal_version=v, consumption_percentage=pct, status="consumed" if pct == 100 else "partial",
                                                     recorded_by=nurse, recorded_at=when, nutrition_snapshot=nut)
        ClinicalAlert.objects.create(patient=P["karim"], alert_type="low_intake", severity="warning",
                                     message="Intake has been below half of the served meal at the last three recorded meals.", metadata={})
        # a reported possible reaction (Tahmina, fish suspected): adverse-reaction report + critical alert, no automatic substitute
        cons = MealConsumptionRecord.objects.create(patient=P["tahmina"], meal=M["Fresh apple"], meal_version=M["Fresh apple"].versions.first(), consumption_percentage=100,
                                                    status="consumed", recorded_by=nurse, recorded_at=timezone.now() - timedelta(days=1, hours=3),
                                                    reported_symptoms="Itchy rash on the arms about 30 minutes after eating", nutrition_snapshot={})
        AdverseReactionReport.objects.create(patient=P["tahmina"], meal=M["Fresh apple"], consumption=cons, description=cons.reported_symptoms, reported_by=nurse, escalated=True,
                                             escalation_notes="Automatic escalation: reported symptoms need clinical review.")
        ClinicalAlert.objects.create(patient=P["tahmina"], alert_type="adverse_reaction", severity="critical",
                                     message="Possible adverse/allergic reaction after 'Fresh apple': itchy rash. Clinical review required; automated recommendations are paused.",
                                     metadata={"consumption_id": str(cons.id)})
        ClinicalAlert.objects.create(patient=P["rahim"], alert_type="nutrition_deviation", severity="warning",
                                     message="Sodium intake yesterday was above the prescribed daily maximum of 2000 mg.", metadata={"nutrient": "sodium_mg"})
