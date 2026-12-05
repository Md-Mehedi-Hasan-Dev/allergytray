"""Daily intake summary against clinician-prescribed targets. Missing nutrient values are never zero.
Intake = sum(meal nutrient x fraction eaten). If any eaten meal lacks a figure the total is INCOMPLETE: `value` is None and `lower_bound` holds
what is known. Missing figures only add, so `lower_bound > max` is a proven excess even with missing data; a shortfall is judged only on complete
data and only once the day has ended (otherwise it is just 'not reached yet')."""
from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional

from django.utils import timezone

from apps.patients.models import Patient
from apps.tracking.models import MealConsumptionRecord

EATEN_STATUSES = {"consumed", "partial"}


def _fraction(rec: MealConsumptionRecord) -> float:
    if rec.status not in EATEN_STATUSES:
        return 0.0
    return max(0.0, min(100.0, float(rec.consumption_percentage or 0))) / 100.0


def summarize_day(patient: Patient, day: date, *, today: Optional[date] = None) -> Dict[str, Any]:
    today = today or timezone.localdate()
    records: List[MealConsumptionRecord] = list(MealConsumptionRecord.objects.filter(patient=patient, recorded_at__date=day).select_related("meal").order_by("recorded_at"))
    known: Dict[str, float] = {}
    incomplete: Dict[str, List[str]] = {}
    seen_codes = set()
    for rec in records:
        frac = _fraction(rec)
        for code, payload in (rec.nutrition_snapshot or {}).items():
            seen_codes.add(code)
            if frac == 0.0:
                continue
            if payload.get("value") is not None:
                known[code] = known.get(code, 0.0) + float(payload["value"]) * frac
            else:
                known[code] = known.get(code, 0.0) + float(payload.get("lower_bound") or 0.0) * frac
                incomplete.setdefault(code, []).append(rec.meal.name)
    nutrients: Dict[str, Dict[str, Any]] = {}
    for code in sorted(seen_codes | set(known)):
        is_inc = code in incomplete
        nutrients[code] = {"value": None if is_inc else round(known.get(code, 0.0), 2), "lower_bound": round(known.get(code, 0.0), 2),
                           "status": "INCOMPLETE" if is_inc else "COMPLETE", "missing_for": incomplete.get(code, [])}
    day_closed = day < today
    comparisons = []
    for t in patient.nutrition_targets.filter(is_active=True, period="daily").order_by("nutrient_code"):
        n = nutrients.get(t.nutrient_code)
        lo = float(n["lower_bound"]) if n else 0.0
        complete = bool(n) and n["status"] == "COMPLETE"
        mx = float(t.max_value) if t.max_value is not None else None
        mn = float(t.min_value) if t.min_value is not None else None
        tv = float(t.target_value) if t.target_value is not None else None
        if n is None:
            state = "no_data"
        elif mx is not None and lo > mx:
            state = "over"
        elif not complete:
            state = "unknown"
        elif mn is not None and day_closed and lo < mn:
            state = "under"
        elif mn is not None and lo < mn:
            state = "not_yet"
        else:
            state = "within"
        comparisons.append({"nutrient_code": t.nutrient_code, "unit": t.unit, "actual": n["value"] if n else None, "lower_bound": lo if n else None,
                            "min": mn, "max": mx, "target": tv, "state": state, "approved": t.approved_by_id is not None})
    return {"date": day.isoformat(), "meals_recorded": len(records), "day_closed": day_closed, "nutrients": nutrients, "targets": comparisons,
            "records": [{"id": str(r.id), "meal": r.meal.name, "status": r.status, "percent": float(r.consumption_percentage), "at": r.recorded_at.isoformat(),
                         "symptoms": r.reported_symptoms} for r in records]}
