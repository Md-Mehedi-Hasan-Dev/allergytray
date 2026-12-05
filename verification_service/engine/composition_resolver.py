"""Composition resolution: expand every meal ingredient through the relationship graph."""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

from verification_service.engine.graph import Exposure, compute_exposure, edges_from_payload


def resolve_compositions(normalized_ingredients: List[Dict[str, Any]], relationship_graph: List[Dict[str, Any]],
                         allergen_components: List[Dict[str, Any]], *, names: Optional[Dict[str, str]] = None,
                         extra_start_ids: Iterable[str] = (), max_depth: int = 12) -> Dict[str, Any]:
    """Per-ingredient composition status plus the closure `Exposure` used by later stages.
    `extra_start_ids` expands patient allergens and cross-contact allergens too (e.g. a declared 'tree nut' vs an almond allergy)."""
    edges = edges_from_payload(relationship_graph, allergen_components)
    names = dict(names or {})
    for ing in normalized_ingredients:
        if ing.get("matched_ingredient_id") and ing.get("original_input"):
            names.setdefault(str(ing["matched_ingredient_id"]), ing["original_input"])
    starts = [str(i["matched_ingredient_id"]) for i in normalized_ingredients if i.get("matched_ingredient_id")]
    starts += [str(x) for x in extra_start_ids if x]
    exposure: Exposure = compute_exposure(starts, edges, names, max_depth)

    resolved: List[Dict[str, Any]] = []
    incomplete: List[Dict[str, Any]] = []
    for ing in normalized_ingredients:
        iid = ing.get("matched_ingredient_id")
        entry: Dict[str, Any] = {"ingredient_id": iid, "name": ing.get("original_input"),
                                 "composition_status": "verified" if ing.get("composition_verified") else "unverified",
                                 "reachable_definitive": [], "reachable_possible": []}
        if not iid:
            entry["composition_status"] = "unknown_identity"
            incomplete.append(ing)
        else:
            c = exposure.closures.get(str(iid))
            if c:
                entry["reachable_definitive"] = sorted(c.definitive_ids())
                entry["reachable_possible"] = sorted(c.possible_ids())
            if ing.get("verification_status") == "rejected":
                entry["composition_status"] = "unverified"
            if entry["composition_status"] != "verified":
                incomplete.append(ing)
        resolved.append(entry)
    return {"resolved": resolved, "incomplete_compositions": incomplete, "exposure": exposure,
            "cycles": exposure.cycles, "truncated": exposure.truncated}
