"""Nutrition data quality gate. From the dataset analysis: in a 40,000-record USDA-derived file ~36% of SR Legacy records had energy
roughly 4.184x the Atwater estimate (kJ stored in a kcal column), and 8.8% of records broke physical limits. Records like these must never
be 'VERIFIED' and must raise a warning, not pass silently. All checks work on values normalised to a per-100 g/ml basis."""
from __future__ import annotations

from typing import Dict, List, Optional

CORE_NUTRIENTS = ["energy_kcal", "protein_g", "carbohydrate_g", "fat_g", "sodium_mg"]   # decide a verdict by default
_TOL = 0.5


def atwater_energy(protein: float, carbohydrate: float, fat: float) -> float:
    return 4 * protein + 4 * carbohydrate + 9 * fat


def energy_unit_suspect(values: Dict[str, float]) -> Optional[str]:
    needed = ("energy_kcal", "protein_g", "carbohydrate_g", "fat_g")
    if any(values.get(k) is None for k in needed):
        return None
    est = atwater_energy(values["protein_g"], values["carbohydrate_g"], values["fat_g"])
    if est <= 5:
        return None
    ratio = values["energy_kcal"] / est
    if 3.6 <= ratio <= 4.8:
        return f"energy {values['energy_kcal']:.0f} is {ratio:.2f}x the macronutrient estimate: looks like kJ stored as kcal"
    return None


def plausibility_problems(values: Dict[str, float]) -> List[str]:
    out: List[str] = []
    g = values.get
    if any(v is not None and v < 0 for v in values.values()):
        out.append("negative value")
    if g("energy_kcal") is not None and g("energy_kcal") > 900:
        out.append("energy above 900 kcal per 100 g")
    if sum(x for x in (g("carbohydrate_g"), g("fat_g"), g("protein_g")) if x is not None) > 100 + _TOL:
        out.append("carbohydrate + fat + protein exceeds 100 g per 100 g")
    if g("sugar_g") is not None and g("carbohydrate_g") is not None and g("sugar_g") > g("carbohydrate_g") + _TOL:
        out.append("sugar exceeds carbohydrate")
    if g("saturated_fat_g") is not None and g("fat_g") is not None and g("saturated_fat_g") > g("fat_g") + _TOL:
        out.append("saturated fat exceeds total fat")
    if g("fiber_g") is not None and g("carbohydrate_g") is not None and g("fiber_g") > g("carbohydrate_g") + _TOL:
        out.append("fiber exceeds carbohydrate")
    if g("sodium_mg") is not None and g("sodium_mg") > 39400:
        out.append("sodium above that of pure salt")
    return out


def quality_problems(values: Dict[str, float]) -> List[str]:
    problems = plausibility_problems(values)
    kj = energy_unit_suspect(values)
    if kj:
        problems.append(kj)
    return problems


def per_100(value: float, reference_quantity: float) -> float:
    return value * 100.0 / reference_quantity if reference_quantity else value


def ingredient_values_per_100(rows) -> Dict[str, float]:
    """rows: iterable of IngredientNutrition. Returns {nutrient_code: value per 100 g/ml}."""
    out: Dict[str, float] = {}
    for r in rows:
        if r.reference_unit in {"g", "ml"}:
            out[r.nutrient.code] = per_100(float(r.nutrient_value), float(r.reference_quantity))
    return out
