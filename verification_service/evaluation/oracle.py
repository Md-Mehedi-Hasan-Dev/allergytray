"""Independent oracle for evaluation: the SPECIFICATION restated as a decision table (not engine code).
confirmed + (direct | validated path at any depth | is_a)  -> UNSAFE      suspected/unverified + same -> WARNING
any active + (unvalidated or weak link)                   -> WARNING     ruled_out, or no link       -> SAFE"""
from __future__ import annotations

ACTIVE = {"confirmed", "suspected", "unverified"}
DEFINITIVE_LINKS = {"direct", "validated_1hop", "validated_2hop", "taxonomy_child", "component_confirmed"}
POSSIBLE_LINKS = {"unvalidated_1hop", "may_contain", "component_unconfirmed", "validated_then_weak"}


def expected(allergy_status: str, link: str) -> str:
    if link == "none" or allergy_status not in ACTIVE:
        return "SAFE"
    if link in DEFINITIVE_LINKS:
        return "UNSAFE" if allergy_status == "confirmed" else "WARNING"
    if link in POSSIBLE_LINKS:
        return "WARNING"
    raise ValueError(link)
