"""Advisory allergen keyword hints for ingredient NAMES: a heuristic aid for humans, never a clinical rule. Derived from the dataset audit
(recipe text mentions soy sauce, ghee, pesto, pasta without listing the allergen; name similarity confuses 'butternut squash' with 'butter')."""
from __future__ import annotations

import re
from typing import Dict, Set

ALLERGEN_PATTERNS: Dict[str, str] = {
    "dairy": r"(?<!coconut )(?<!almond )(?<!soy )(?<!oat )(?<!rice )\bmilk\b|buttermilk|(?<!peanut )(?<!almond )(?<!cocoa )(?<!shea )\bbutter\b(?!nut)|\bghee\b|cheese|mozzarella|parmesan|paneer|\bcream\b|yogh?urt|\bcurd\b|\bkhoa\b|\bwhey\b|\bcasein",
    "wheat": r"\bpasta\b|(?<!zucchini )noodle|\bbread|breadcrumb|\bbuns?\b|\bflour\b|\bpav\b|kulcha|\bnaan\b|\broti\b|\bbhature\b|tortilla|couscous|\bsoy sauce\b|\bpizza\b|\bcracker|\bwheat\b|\bbarley\b|\bseitan\b|\bcroutons?\b",
    "soy": r"\bsoy\b|soybean|\btofu\b|\bedamame\b|\bmiso\b|\btempeh\b|soy sauce",
    "egg": r"(?<!plant)\beggs?\b(?!plant)|omelet|mayonnaise|\bmayo\b|meringue",
    "tree_nut": r"almond|cashew|walnut|pecan|pistachio|hazelnut|pine nut|\bpesto\b|macadamia|\bnuts?\b(?!meg)",
    "peanut": r"peanut|groundnut",
    "fish": r"\bfish\b|salmon|\btuna\b|anchov|\bcod\b|tilapia|sardine|mackerel",
    "shellfish": r"shrimp|prawn|\bcrab|lobster|shellfish|oyster|\bclam|mussel|scallop",
    "sesame": r"sesame|tahini",
}
_COMPILED = {k: re.compile(v, re.I) for k, v in ALLERGEN_PATTERNS.items()}


def allergen_keys(text: str) -> Set[str]:
    t = str(text or "").lower()
    return {k for k, rx in _COMPILED.items() if rx.search(t)}
