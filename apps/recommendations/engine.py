"""Deterministic alternative-meal recommendation. Safety is a HARD constraint applied before any scoring:
tier 0 SAFE for this patient (always first); tier 1 WARNING (only if include_warnings, always after every SAFE option, flagged); UNSAFE/FAILED never shown.
Within a tier: weighted mean of per-nutrient similarity sim = 1 - min(|alt-src| / max(|src|,1), 1). A nutrient unknown for either meal is LEFT OUT and
reported (never scored as zero similarity); `data_coverage` shows how much weight was known. A reported possible allergic reaction pauses recommendations."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from django.conf import settings

from apps.diet_planning.services import EXCLUDED_MEAL_STATES, _hard_excluded, _preference_score, assert_no_open_reaction
from apps.meals.models import Meal
from apps.verification.services import current_version, run_meal_verification, screen_meal

DEFAULT_WEIGHTS = {"energy_kcal": 1.0, "protein_g": 1.0, "carbohydrate_g": 1.0, "fat_g": 1.0, "preference": 0.5}
LABELS = {"energy_kcal": "energy", "protein_g": "protein", "carbohydrate_g": "carbohydrate", "fat_g": "fat"}


def similarity(alt: Optional[float], src: Optional[float]) -> Optional[float]:
    if alt is None or src is None:
        return None
    return 1.0 - min(abs(alt - src) / max(abs(src), 1.0), 1.0)


def _values(report: Dict[str, Any]) -> Dict[str, Optional[float]]:
    return {c: (v or {}).get("value") for c, v in ((report.get("_nutrition") or {}).get("nutrients") or {}).items()}


def score_candidate(src, alt, weights, preference) -> Dict[str, Any]:
    total, known, parts, unknown = 0.0, 0.0, [], []
    for code, label in LABELS.items():
        w = float(weights.get(code, 1.0))
        s = similarity(alt.get(code), src.get(code))
        if s is None:
            unknown.append(label)
            continue
        total += w * s
        known += w
        parts.append(f"{label} {(alt[code] - src[code]) / max(abs(src[code]), 1.0) * 100:+.0f}%")
    wp = float(weights.get("preference", 0.5))
    total += wp * (preference + 1) / 2
    known += wp
    full = sum(float(weights.get(c, 1.0)) for c in LABELS) + wp
    return {"score": round(total / known, 4) if known else 0.0, "data_coverage": round(known / full, 3) if full else 0.0, "differences": parts, "unknown_nutrients": unknown}


def recommend_alternatives(*, patient, source_meal: Meal, actor, limit: int = 5, include_warnings: bool = False, same_category: bool = True) -> Dict[str, Any]:
    assert_no_open_reaction(patient)
    weights = {**DEFAULT_WEIGHTS, **getattr(settings, "RECOMMENDATION_WEIGHTS", {})}
    src_report = screen_meal(patient=patient, meal=source_meal)
    src_values = _values(src_report)
    pool = Meal.objects.filter(is_active=True, is_available=True).exclude(pk=source_meal.pk).exclude(status__in=EXCLUDED_MEAL_STATES)
    if same_category:
        pool = pool.filter(category=source_meal.category)
    ranked, excluded = [], {"unsafe_or_failed": 0, "warning_hidden": 0, "no_recipe": 0, "hard_excluded": 0}
    for meal in pool:
        version = current_version(meal)
        if not version or not hasattr(version, "recipe"):
            excluded["no_recipe"] += 1
            continue
        names = [ri.ingredient.canonical_name for ri in version.recipe.ingredients.select_related("ingredient")]
        if not names or _hard_excluded(patient, names):
            excluded["hard_excluded"] += 1
            continue
        report = screen_meal(patient=patient, meal=meal)
        cls = report.get("classification")
        if cls in {"UNSAFE", "FAILED"}:
            excluded["unsafe_or_failed"] += 1
            continue
        if cls == "WARNING" and not include_warnings:
            excluded["warning_hidden"] += 1
            continue
        sc = score_candidate(src_values, _values(report), weights, _preference_score(patient, meal, names))
        ranked.append({"tier": 0 if cls == "SAFE" else 1, "meal": meal, "classification": cls, **sc})
    ranked.sort(key=lambda r: (r["tier"], -r["score"], r["meal"].name))
    results: List[Dict[str, Any]] = []
    for r in ranked[:limit]:
        run = run_meal_verification(patient=patient, meal=r["meal"], requested_by=actor, purpose="alternative")   # persisted for the shortlist only
        if run.classification in {"UNSAFE", "FAILED"}:
            continue
        why = (", ".join(r["differences"]) or "nutrition comparison not possible") + " compared with the original"
        if r["unknown_nutrients"]:
            why += f"; unknown: {', '.join(r['unknown_nutrients'])}"
        results.append({"meal_id": str(r["meal"].id), "meal_name": r["meal"].name, "category": r["meal"].category, "classification": run.classification, "score": r["score"],
                        "data_coverage": r["data_coverage"], "verification_run_id": str(run.id),
                        "explanation": f"{'Safe for this patient' if run.classification == 'SAFE' else 'WARNING: needs clinical review before use'}. {why}. A recommendation is not an approval.",
                        "needs_review": run.classification != "SAFE"})
    return {"source": {"meal_id": str(source_meal.id), "meal_name": source_meal.name, "classification": src_report.get("classification"), "headline": src_report.get("headline", "")},
            "alternatives": results, "excluded_counts": excluded, "weights": weights}
