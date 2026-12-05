"""Programmatic golden-case generator for the deterministic verification engine."""
from __future__ import annotations

import itertools
from typing import Any, Dict, Iterator, Tuple

from verification_service.tests.helpers import allergy, ing, rel, request

STATUSES = ["confirmed", "suspected", "unverified", "ruled_out"]
LINKS = ["none", "direct", "validated_1hop", "validated_2hop", "taxonomy_child", "component_confirmed",
         "unvalidated_1hop", "may_contain", "component_unconfirmed", "validated_then_weak"]


def build(status: str, link: str):
    graph, components, ings = [], [], [ing("rice", "Rice")]
    if link == "direct":
        ings.append(ing("A", "Allergen"))
    elif link != "none":
        ings.append(ing("X", "Composite"))
        if link == "validated_1hop":
            graph = [rel("X", "A", "contains")]
        elif link == "validated_2hop":
            graph = [rel("X", "M", "contains"), rel("M", "A", "derived_from")]
        elif link == "taxonomy_child":
            ings[-1] = ing("C", "Child")
            graph = [rel("C", "A", "is_a")]
        elif link == "component_confirmed":
            components = [{"ingredient_id": "X", "allergen_ingredient_id": "A", "is_confirmed": True}]
        elif link == "unvalidated_1hop":
            graph = [rel("X", "A", "derived_from", validated=False)]
        elif link == "may_contain":
            graph = [rel("X", "A", "may_contain", validated=True)]
        elif link == "component_unconfirmed":
            components = [{"ingredient_id": "X", "allergen_ingredient_id": "A", "is_confirmed": False}]
        elif link == "validated_then_weak":
            graph = [rel("X", "M", "contains"), rel("M", "A", "may_contain")]
    # a patient whose only allergy was ruled out is documented as "no known allergy" (otherwise the record contradicts itself)
    doc = "no_known_allergy" if status == "ruled_out" else "known_allergies"
    return request(allergies=[allergy("A", status, "severe", "Allergen")], status=doc, ingredients=ings, graph=graph, components=components,
                   names={"A": "Allergen", "M": "Mid", "X": "Composite", "C": "Child"})


def allergy_matrix() -> Iterator[Tuple[str, str, Any]]:
    for status, link in itertools.product(STATUSES, LINKS):
        yield status, link, build(status, link)


def _noise_cases() -> Iterator[Tuple[str, Dict[str, Any]]]:
    """Cases whose correct answer is 'never SAFE' because required information is missing."""
    yield "empty_recipe", dict(ingredients=[])
    yield "zero_quantity", dict(ingredients=[ing("rice", qty=0)])
    yield "status_unknown", dict(status="unknown")
    yield "status_incomplete", dict(status="incomplete")
    yield "status_typo", dict(status="nka")
    yield "unverified_ingredient", dict(ingredients=[ing("rice", verified=False)])
    yield "no_cross_contact_review", dict(reviewed=False)
    yield "profile_incomplete", dict(profile_complete=False)
    yield "allergy_profile_unverified", dict(profile_verified=False)
    yield "missing_nutrition", dict(nutrition={"overall_status": "UNKNOWN", "nutrients": {}})
    yield "estimated_nutrition", dict(nutrition={"overall_status": "ESTIMATED", "nutrients": {}})


def never_safe_cases() -> Iterator[Tuple[str, Any]]:
    for name, kw in _noise_cases():
        yield name, request(**kw)
