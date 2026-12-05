"""Ingredient name normalization - deterministic, no ML. Candidates are suggestions for a HUMAN; similarity never establishes allergenic equivalence.

Lessons from the dataset analysis (258 real ingredient strings vs 8,158 reference foods): only ~40% matched exactly, so a safe workflow must
handle "no confident match"; rapidfuzz's default WRatio scorer scores any substring match as 90 ('butternut squash' -> 'butter',
'coconut milk' -> 'milk'), so the strict plain ratio is used; a keyword check flags candidates whose allergen content visibly differs."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional

from django.conf import settings
from rapidfuzz import fuzz, process

from apps.ingredients.models import Ingredient, IngredientSynonym
from verification_service.engine.keywords import allergen_keys

_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)
_WS_RE = re.compile(r"\s+")


def normalize_ingredient_text(value) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value)).casefold().strip()
    return _WS_RE.sub(" ", _PUNCT_RE.sub(" ", text)).strip()


@dataclass
class NormalizationResult:
    original_input: str
    normalized_input: str
    matched_ingredient_id: Optional[str]
    matched_canonical_name: Optional[str]
    matching_method: str
    matching_score: Optional[float]
    review_required: bool
    verification_status: Optional[str]
    candidates: List[Dict]

    def to_dict(self) -> dict:
        return asdict(self)


def _candidate(ing, score: float, method: str, query: str, **extra) -> Dict:
    diff = sorted(allergen_keys(query) ^ allergen_keys(ing.canonical_name))
    out = {"id": str(ing.id), "name": ing.canonical_name, "score": round(float(score), 2), "method": method, "verification_status": ing.verification_status}
    if diff:
        out["allergen_keyword_mismatch"] = diff
        out["warning"] = f"Allergen keywords differ ({', '.join(diff)}): these are probably NOT the same ingredient."
    out.update(extra)
    return out


def search_ingredient_matches(name: str, limit: int = 8) -> NormalizationResult:
    original = name or ""
    normalized = normalize_ingredient_text(original)
    base = dict(original_input=original, normalized_input=normalized)
    if not normalized:
        return NormalizationResult(**base, matched_ingredient_id=None, matched_canonical_name=None, matching_method="empty", matching_score=None,
                                   review_required=True, verification_status=None, candidates=[])
    exact = Ingredient.objects.filter(normalized_name=normalized, is_active=True).first()
    if exact:
        return NormalizationResult(**base, matched_ingredient_id=str(exact.id), matched_canonical_name=exact.canonical_name, matching_method="exact_name",
                                   matching_score=100.0, review_required=False, verification_status=exact.verification_status,
                                   candidates=[{"id": str(exact.id), "name": exact.canonical_name, "score": 100.0, "method": "exact_name"}])
    syn = IngredientSynonym.objects.select_related("ingredient").filter(normalized_synonym=normalized, is_active=True, ingredient__is_active=True).first()
    if syn:
        ing = syn.ingredient
        return NormalizationResult(**base, matched_ingredient_id=str(ing.id), matched_canonical_name=ing.canonical_name, matching_method="synonym",
                                   matching_score=100.0, review_required=False, verification_status=ing.verification_status,
                                   candidates=[{"id": str(ing.id), "name": ing.canonical_name, "score": 100.0, "method": "synonym"}])
    active = list(Ingredient.objects.filter(is_active=True).only("id", "canonical_name", "normalized_name", "verification_status")[:10000])
    candidates: List[Dict] = []
    seen = set()
    tokens = set(normalized.split())
    scored = []
    for ing in active:
        inter = tokens & set(ing.normalized_name.split())
        if inter:
            scored.append((ing, 100.0 * len(inter) / len(tokens | set(ing.normalized_name.split()))))
    for ing, sc in sorted(scored, key=lambda x: -x[1])[:limit]:
        candidates.append(_candidate(ing, sc, "token_overlap", normalized))
        seen.add(str(ing.id))
    threshold = getattr(settings, "FUZZY_MATCH_CANDIDATE_THRESHOLD", 85)
    by_id = {str(i.id): i for i in active}
    corpus = {k: v.normalized_name for k, v in by_id.items()}
    if corpus:
        for _t, score, key in process.extract(normalized, corpus, scorer=fuzz.ratio, limit=limit):
            if score >= threshold and key not in seen:
                candidates.append(_candidate(by_id[key], score, "similar_spelling", normalized, note="Similar spelling is NOT clinical equivalence"))
                seen.add(key)
    return NormalizationResult(**base, matched_ingredient_id=None, matched_canonical_name=None, matching_method="ambiguous" if candidates else "no_match",
                               matching_score=None, review_required=bool(candidates), verification_status=None, candidates=candidates[:limit])
