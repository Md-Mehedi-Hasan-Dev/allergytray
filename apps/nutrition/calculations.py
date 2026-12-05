"""Deterministic nutrition calculation.   contribution = (ingredient quantity / reference quantity) x nutrient value

Missing data is NEVER treated as zero:
  * an ingredient with no figure for a nutrient makes that nutrient's meal total INCOMPLETE (value=None) and exposes `lower_bound` = the sum of
    the figures that do exist. Missing figures only add, so a lower bound above an upper limit still proves a violation.
  * status per nutrient: VERIFIED | ESTIMATED | INCOMPLETE | UNKNOWN
  * the OVERALL status only considers CORE nutrients plus any nutrient the patient's rules mention, so an unrelated gap (e.g. vitamin C, missing
    for ~43% of records in the analysed data) does not block a meal."""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional

from apps.nutrition.models import IngredientNutrition, NutritionMeasurement
from apps.nutrition.quality import CORE_NUTRIENTS, ingredient_values_per_100, quality_problems

UNIT_ALIASES = {"gram": "g", "grams": "g", "kilogram": "kg", "kilograms": "kg", "milligram": "mg", "milligrams": "mg", "liter": "l", "litre": "l",
                "milliliter": "ml", "millilitre": "ml", "pcs": "piece", "pc": "piece", "pieces": "piece"}
MASS = {"ug": Decimal("0.000001"), "mg": Decimal("0.001"), "g": Decimal("1"), "kg": Decimal("1000")}
VOLUME = {"ml": Decimal("1"), "l": Decimal("1000"), "tsp": Decimal("5"), "tbsp": Decimal("15"), "cup": Decimal("240")}
_VAR_RE = re.compile(r"nutrients\.([a-z0-9_]+)\.value")


def normalize_unit(unit: str) -> str:
    u = (unit or "").strip().lower()
    return UNIT_ALIASES.get(u, u)


def convert_quantity(quantity: Decimal, from_unit: str, to_unit: str, *, density_g_per_ml: Optional[Decimal] = None,
                     unit_weights: Optional[Dict[str, Any]] = None) -> Optional[Decimal]:
    """Convert between units. Returns None when no honest conversion exists (never guesses)."""
    f, t = normalize_unit(from_unit), normalize_unit(to_unit)
    q = Decimal(quantity)
    if f == t:
        return q
    if unit_weights and f in unit_weights and t in MASS:
        return q * Decimal(str(unit_weights[f])) / MASS[t]
    if f in MASS and t in MASS:
        return q * MASS[f] / MASS[t]
    if f in VOLUME and t in VOLUME:
        return q * VOLUME[f] / VOLUME[t]
    if density_g_per_ml:
        d = Decimal(str(density_g_per_ml))
        if f in VOLUME and t in MASS:
            return q * VOLUME[f] * d / MASS[t]
        if f in MASS and t in VOLUME:
            return q * MASS[f] / d / VOLUME[t]
    try:
        return q * Decimal(NutritionMeasurement.objects.get(from_unit=f, to_unit=t).factor)
    except NutritionMeasurement.DoesNotExist:
        try:
            return q / Decimal(NutritionMeasurement.objects.get(from_unit=t, to_unit=f).factor)
        except NutritionMeasurement.DoesNotExist:
            return None


def contribution_for_ingredient(*, ingredient_id, quantity: Decimal, unit: str, nutrient_code: Optional[str] = None, ingredient=None) -> List[Dict[str, Any]]:
    qs = IngredientNutrition.objects.filter(ingredient_id=ingredient_id).select_related("nutrient")
    if nutrient_code:
        qs = qs.filter(nutrient__code=nutrient_code)
    meta = getattr(ingredient, "metadata", None) or {}
    density, weights = meta.get("density_g_per_ml"), meta.get("unit_weights")
    results = []
    for row in qs:
        base = {"nutrient_code": row.nutrient.code, "unit": row.nutrient.unit}
        converted = convert_quantity(Decimal(quantity), unit, row.reference_unit, density_g_per_ml=density, unit_weights=weights)
        if converted is None:
            results.append({**base, "value": None, "status": "UNKNOWN", "reason": f"Cannot convert {unit} to {row.reference_unit}"})
            continue
        if not row.reference_quantity:
            results.append({**base, "value": None, "status": "INCOMPLETE", "reason": "Invalid reference quantity"})
            continue
        value = (converted / Decimal(row.reference_quantity)) * Decimal(row.nutrient_value)
        for factor in (row.edible_portion_factor, row.cooking_yield_factor, row.retention_factor):
            if factor is not None:
                value *= Decimal(factor)
        results.append({**base, "value": value, "status": "VERIFIED" if row.verification_status == "verified" else "ESTIMATED", "reason": None})
    return results


def required_nutrient_codes(*, targets: Iterable[Any] = (), constraints: Iterable[Any] = (), restrictions: Iterable[Any] = ()) -> List[str]:
    """Nutrient codes the patient's own rules refer to (so they are reported even when no data exists)."""
    codes = set(CORE_NUTRIENTS)
    for t in targets:
        codes.add(t.nutrient_code)
    for c in constraints:
        codes.update(_VAR_RE.findall(str(getattr(c, "expression", c))))
    for r in restrictions:
        if r.restriction_type == "nutrient":
            codes.add(r.target_key)
    return sorted(codes)


def calculate_meal_nutrition(recipe_ingredients, *, required: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    """Aggregate nutrition for a recipe with explicit completeness, bounds and quality flags."""
    ris = list(recipe_ingredients)
    per_ing: List[Dict[str, Dict[str, Any]]] = []
    names: List[str] = []
    no_data: List[str] = []
    quality_flags: List[str] = []
    for ri in ris:
        ingredient = getattr(ri, "ingredient", None)
        name = getattr(ingredient, "canonical_name", None) or str(ri.ingredient_id)
        names.append(name)
        contribs = contribution_for_ingredient(ingredient_id=ri.ingredient_id, quantity=Decimal(ri.quantity), unit=ri.unit, ingredient=ingredient)
        per_ing.append({c["nutrient_code"]: c for c in contribs})
        if not contribs:
            no_data.append(name)
            continue
        rows = IngredientNutrition.objects.filter(ingredient_id=ri.ingredient_id).select_related("nutrient")
        for problem in quality_problems(ingredient_values_per_100(rows)):
            quality_flags.append(f"{name}: {problem}")

    codes = set(required or CORE_NUTRIENTS) | {c for d in per_ing for c in d}
    nutrients: Dict[str, Dict[str, Any]] = {}
    for code in sorted(codes):
        known, present, missing, verified_all, unit = Decimal("0"), 0, [], True, ""
        for name, d in zip(names, per_ing):
            c = d.get(code)
            if c is None or c["value"] is None:
                missing.append(name)
                continue
            unit = unit or c["unit"]
            known += c["value"]
            present += 1
            verified_all = verified_all and c["status"] == "VERIFIED"
        total = len(ris)
        if total and not missing:
            nutrients[code] = {"value": float(known), "unit": unit, "status": "VERIFIED" if verified_all else "ESTIMATED", "coverage": 1.0, "missing_ingredients": []}
        elif present:
            nutrients[code] = {"value": None, "lower_bound": float(known), "unit": unit, "status": "INCOMPLETE", "coverage": round(present / total, 3), "missing_ingredients": missing}
        else:
            nutrients[code] = {"value": None, "unit": unit, "status": "UNKNOWN", "coverage": 0.0, "missing_ingredients": missing}

    relevant = set(required or CORE_NUTRIENTS) | set(CORE_NUTRIENTS)
    statuses = {nutrients[c]["status"] for c in relevant if c in nutrients}
    if not ris or "UNKNOWN" in statuses:
        overall = "UNKNOWN"
    elif "INCOMPLETE" in statuses or no_data:
        overall = "INCOMPLETE"
    elif "ESTIMATED" in statuses:
        overall = "ESTIMATED"
    else:
        overall = "VERIFIED"
    return {"nutrients": nutrients, "overall_status": overall, "ingredients_missing_nutrition": no_data, "quality_flags": sorted(set(quality_flags))}
