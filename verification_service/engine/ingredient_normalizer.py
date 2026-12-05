"""Ingredient normalization stage - deterministic text processing. Fuzzy similarity is a *hint only*, reported for ingredients without a
registry id, and never establishes that two ingredients share allergenic properties. (Dataset analysis: rapidfuzz's default WRatio gave
substring matches a flat 90, matching 'butternut squash' to 'butter'. The plain ratio scorer is used instead.)"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, List

from rapidfuzz import fuzz

_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)
_WS_RE = re.compile(r"\s+")


def normalize_text(value: str) -> str:
    text = unicodedata.normalize("NFKC", value or "").casefold().strip()
    return _WS_RE.sub(" ", _PUNCT_RE.sub(" ", text)).strip()


def normalize_ingredients(ingredients: List[Dict[str, Any]]) -> Dict[str, Any]:
    results, review_required = [], False
    for item in ingredients:
        original = item.get("name") or ""
        normalized = normalize_text(original)
        matched_id = item.get("ingredient_id") or None
        method = "provided_id" if matched_id else "unmatched"
        hints = []
        if not matched_id:
            for cand in item.get("alias_candidates") or []:
                hints.append({"id": cand.get("id"), "name": cand.get("name"),
                              "score": round(float(fuzz.ratio(normalized, normalize_text(cand.get("name", "")))), 1)})
            if hints:
                method = "fuzzy_candidate"
        review_required = review_required or matched_id is None
        results.append({"original_input": original, "normalized_input": normalized, "matched_ingredient_id": matched_id,
                        "matching_method": method, "matching_score": 100.0 if matched_id else None, "review_required": matched_id is None,
                        "verification_status": item.get("verification_status"), "category": item.get("category"),
                        "quantity": item.get("quantity"), "unit": item.get("unit"),
                        "composition_verified": bool(item.get("composition_verified")), "fuzzy_hints": hints})
    return {"ingredients": results, "review_required": review_required}
