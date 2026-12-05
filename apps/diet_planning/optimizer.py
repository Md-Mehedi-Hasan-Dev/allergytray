"""Constrained meal-plan optimizer (OR-Tools CP-SAT). Pure Python (no Django), so it is independently testable.

MODEL  x[d,s,i] in {0,1}: candidate i served in slot s on day d; exactly one per (day, slot); daily totals in integer arithmetic (values x10).
HARD (never traded against the objective): only SAFE meals (WARNING only if allowed, then heavily penalised; UNSAFE never); clinician-approved
daily limits (min/max); a meal whose value for a hard-limited nutrient is UNKNOWN is excluded (never zero-filled); variety (same meal not in the
same slot on consecutive days, at most `max_repeat` times per plan). Portion factors are separate candidates of the same meal.
SOFT: relative deviation |T - target| / target per nutrient, weighted; disliked meals cost a little, liked meals earn a little.
A recommendation is not an approval: the result still needs dietitian review and physician sign-off."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

SCALE = 10
DEV_SCALE = 1000
WARNING_PENALTY = 50_000


@dataclass
class Candidate:
    meal_id: str
    name: str
    slot: str
    classification: str                                # "SAFE" | "WARNING"
    nutrients: Dict[str, Optional[float]]              # None = unknown/incomplete
    preference: float = 0.0
    portion: float = 1.0


@dataclass
class NutrientGoal:
    code: str
    target: Optional[float] = None
    min: Optional[float] = None
    max: Optional[float] = None
    weight: float = 1.0


@dataclass
class PlanResult:
    status: str                                        # OPTIMAL | FEASIBLE | INFEASIBLE | NO_CANDIDATES
    solver: str
    days: List[Dict[str, Any]] = field(default_factory=list)
    objective: Optional[float] = None
    diagnostics: Dict[str, Any] = field(default_factory=dict)
    explanation: List[str] = field(default_factory=list)


def _val(c: Candidate, code: str) -> Optional[int]:
    v = c.nutrients.get(code)
    return None if v is None else int(round(float(v) * SCALE))


def _eligible(cands, goals, allow_warning):
    dropped: Dict[str, List[str]] = {"warning_not_allowed": [], "unknown_for_hard_limit": []}
    hard = [g.code for g in goals if g.min is not None or g.max is not None]
    out = []
    for c in cands:
        if c.classification == "UNSAFE":
            continue
        if c.classification != "SAFE" and not (allow_warning and c.classification == "WARNING"):
            dropped["warning_not_allowed"].append(c.name)
            continue
        if any(c.nutrients.get(code) is None for code in hard):
            dropped["unknown_for_hard_limit"].append(c.name)
            continue
        out.append(c)
    return out, dropped


def _diagnose_infeasible(by_slot, goals) -> List[str]:
    notes = []
    for g in goals:
        if g.max is not None:
            floor = sum(min(c.nutrients[g.code] for c in cs) for cs in by_slot.values() if cs)
            if floor > g.max:
                notes.append(f"Even the lowest-{g.code} meal in every slot adds up to {floor:g} per day, above the daily maximum of {g.max:g}.")
        if g.min is not None:
            ceil = sum(max(c.nutrients[g.code] for c in cs) for cs in by_slot.values() if cs)
            if ceil < g.min:
                notes.append(f"Even the highest-{g.code} meal in every slot reaches only {ceil:g} per day, below the daily minimum of {g.min:g}.")
    return notes or ["The hard limits cannot be met together with the available meals. Add suitable meals or review the limits with the physician."]


def plan_days(candidates: List[Candidate], slots: List[str], days: int, goals: List[NutrientGoal], *, allow_warning: bool = False,
              max_repeat: Optional[int] = None, time_limit_s: float = 8.0) -> PlanResult:
    pool, dropped = _eligible(candidates, goals, allow_warning)
    by_slot = {s: [c for c in pool if c.slot == s] for s in slots}
    diag: Dict[str, Any] = {"candidates_per_slot": {s: len(v) for s, v in by_slot.items()}, "dropped": dropped, "considered": len(candidates), "eligible": len(pool)}
    empty = [s for s, v in by_slot.items() if not v]
    if empty:
        return PlanResult("NO_CANDIDATES", "none", diagnostics=diag, explanation=[
            f"No eligible meal for: {', '.join(empty)}. Candidates were removed because they are UNSAFE, only WARNING, or have unknown values for a hard-limited nutrient."])
    distinct = {s: len({c.meal_id for c in v}) for s, v in by_slot.items()}
    if max_repeat is None:
        max_repeat = max(1, math.ceil(days / max(1, min(distinct.values()))))
    try:
        from ortools.sat.python import cp_model
    except ImportError:                                 # pragma: no cover
        return _greedy(by_slot, slots, days, diag)

    model = cp_model.CpModel()
    x = {(d, s, i): model.NewBoolVar(f"x_{d}_{s}_{i}") for d in range(days) for s in slots for i in range(len(by_slot[s]))}
    for d in range(days):
        for s in slots:
            model.AddExactlyOne(x[(d, s, i)] for i in range(len(by_slot[s])))
    for s in slots:
        groups: Dict[str, List[int]] = {}
        for i, c in enumerate(by_slot[s]):
            groups.setdefault(c.meal_id, []).append(i)
        for mid, idxs in groups.items():
            model.Add(sum(x[(d, s, i)] for d in range(days) for i in idxs) <= max_repeat)
            if len(groups) >= 2:
                for d in range(days - 1):
                    model.Add(sum(x[(d, s, i)] for i in idxs) + sum(x[(d + 1, s, i)] for i in idxs) <= 1)
    cost = []
    for g in goals:
        for d in range(days):
            terms = [v * x[(d, s, i)] for s in slots for i, c in enumerate(by_slot[s]) for v in [_val(c, g.code)] if v is not None]
            total = sum(terms) if terms else 0
            if g.max is not None:
                model.Add(total <= int(round(g.max * SCALE)))
            if g.min is not None:
                model.Add(total >= int(round(g.min * SCALE)))
            if g.target:
                hi = int(round(max(g.target * SCALE * 4, 1)))
                pos, neg = model.NewIntVar(0, hi * 4, f"p_{d}_{g.code}"), model.NewIntVar(0, hi * 4, f"n_{d}_{g.code}")
                model.Add(total - int(round(g.target * SCALE)) == pos - neg)
                cost.append(max(1, int(round(g.weight * DEV_SCALE * SCALE / g.target))) * (pos + neg))
    for d in range(days):
        for s in slots:
            for i, c in enumerate(by_slot[s]):
                pen = int(round(-c.preference * 300)) + (WARNING_PENALTY if c.classification == "WARNING" else 0)
                if pen:
                    cost.append(pen * x[(d, s, i)])
    model.Minimize(sum(cost) if cost else 0)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_s
    solver.parameters.num_search_workers = 1            # single worker + fixed seed => same input, same plan
    solver.parameters.random_seed = 7
    status = solver.Solve(model)
    name = solver.StatusName(status)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return PlanResult("INFEASIBLE" if status == cp_model.INFEASIBLE else name, "cp-sat", diagnostics=diag, explanation=_diagnose_infeasible(by_slot, goals))
    out_days = []
    codes = {g.code for g in goals} | {k for c in pool for k in c.nutrients}
    for d in range(days):
        assigned, picked = {}, []
        for s in slots:
            for i, c in enumerate(by_slot[s]):
                if solver.Value(x[(d, s, i)]):
                    assigned[s] = {"meal_id": c.meal_id, "name": c.name, "classification": c.classification, "portion": c.portion}
                    picked.append(c)
        tot = {}
        for code in codes:
            vals = [c.nutrients.get(code) for c in picked]
            tot[code] = None if any(v is None for v in vals) else round(sum(vals), 2)
        out_days.append({"day": d, "slots": assigned, "totals": tot})
    diag["solver_status"] = name
    return PlanResult(name, "cp-sat", out_days, objective=solver.ObjectiveValue() / (DEV_SCALE * SCALE) if cost else 0.0, diagnostics=diag,
                      explanation=["Optimal plan found under all hard constraints." if name == "OPTIMAL" else "Feasible plan found (time limit reached before proving optimality)."])


def _greedy(by_slot, slots, days, diag) -> PlanResult:   # pragma: no cover - only without ortools
    out_days, used = [], {}
    for d in range(days):
        assigned = {}
        for s in slots:
            c = sorted(by_slot[s], key=lambda c: (used.get((s, c.meal_id), 0), -c.preference, c.name))[0]
            used[(s, c.meal_id)] = used.get((s, c.meal_id), 0) + 1
            assigned[s] = {"meal_id": c.meal_id, "name": c.name, "classification": c.classification, "portion": c.portion}
        out_days.append({"day": d, "slots": assigned, "totals": {}})
    return PlanResult("FEASIBLE", "greedy_fallback", out_days, diagnostics=diag, explanation=["OR-Tools is unavailable: simple rotation used. Hard limits were NOT checked; do not rely on this plan."])


def extract_bounds(expr: Any) -> Dict[str, Tuple[Optional[float], Optional[float]]]:
    """Turn simple therapeutic expressions (AND of LTE/GTE/LT/GT/BETWEEN on nutrients.X.value) into hard bounds."""
    out: Dict[str, List[Optional[float]]] = {}

    def code_of(node) -> Optional[str]:
        if isinstance(node, dict) and "var" in node and str(node["var"]).startswith("nutrients.") and str(node["var"]).endswith(".value"):
            return str(node["var"]).split(".")[1]
        return None

    def walk(e):
        if not isinstance(e, dict):
            return
        op, a = str(e.get("op", "")).upper(), e.get("args", [])
        if op == "AND":
            for sub in a:
                walk(sub)
        elif op in {"LTE", "LT"} and len(a) == 2 and code_of(a[0]) and isinstance(a[1], (int, float)):
            out.setdefault(code_of(a[0]), [None, None])[1] = float(a[1])
        elif op in {"GTE", "GT"} and len(a) == 2 and code_of(a[0]) and isinstance(a[1], (int, float)):
            out.setdefault(code_of(a[0]), [None, None])[0] = float(a[1])
        elif op == "BETWEEN" and len(a) == 3 and code_of(a[0]) and isinstance(a[1], (int, float)) and isinstance(a[2], (int, float)):
            out[code_of(a[0])] = [float(a[1]), float(a[2])]

    walk(expr)
    return {k: (v[0], v[1]) for k, v in out.items()}
