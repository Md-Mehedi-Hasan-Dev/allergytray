import copy

import pytest

from verification_service.engine.orchestrator import VerificationOrchestrator
from verification_service.tests.helpers import allergy, cats, ing, rel, request, run

PEANUT = allergy("peanut", "confirmed", "critical", "Peanut")


def test_clean_meal_is_safe_and_all_gate_checks_pass():
    r = run()
    assert r.classification == "SAFE", r.explanation
    assert all(c.passed for c in r.mandatory_checks) and not r.findings and r.input_hash and r.engine_version


def test_report_is_reproducible():
    a, b = run(allergies=[PEANUT]), run(allergies=[PEANUT])
    assert a.input_hash == b.input_hash and a.classification == b.classification


def test_direct_confirmed_allergy_is_unsafe():
    r = run(allergies=[PEANUT], ingredients=[ing("peanut", "Peanut")])
    assert r.classification == "UNSAFE" and "direct_ingredient_match" in cats(r)


def test_suspected_allergy_direct_match_is_warning_not_unsafe():
    assert run(allergies=[allergy("peanut", "suspected")], ingredients=[ing("peanut")]).classification == "WARNING"


def test_ruled_out_allergy_is_ignored():
    assert run(allergies=[allergy("peanut", "ruled_out")], status="no_known_allergy", ingredients=[ing("peanut")]).classification != "UNSAFE"


def test_two_hop_validated_chain_is_unsafe_with_path_evidence():
    r = run(allergies=[PEANUT], ingredients=[ing("sauce", "Satay sauce")], graph=[rel("sauce", "pb", "contains"), rel("pb", "peanut", "derived_from")],
            names={"pb": "Peanut butter", "peanut": "Peanut"})
    assert r.classification == "UNSAFE"
    f = [x for x in r.findings if x.conflict_category == "validated_derivative_conflict"][0]
    assert "Peanut butter" in f.explanation and f.metadata["depth"] == 2


def test_confirmed_allergenic_component_is_unsafe():
    r = run(allergies=[PEANUT], components=[{"ingredient_id": "rice", "allergen_ingredient_id": "peanut", "is_confirmed": True}])
    assert r.classification == "UNSAFE" and "confirmed_allergenic_component" in cats(r)


@pytest.mark.parametrize("graph,components", [
    ([rel("rice", "peanut", "derived_from", validated=False)], []),
    ([rel("rice", "peanut", "may_contain", validated=True)], []),
    ([], [{"ingredient_id": "rice", "allergen_ingredient_id": "peanut", "is_confirmed": False}]),
])
def test_unvalidated_or_weak_links_to_an_allergen_are_never_silent(graph, components):
    r = run(allergies=[PEANUT], graph=graph, components=components)
    assert r.classification == "WARNING" and "possible_allergen_exposure" in cats(r)


def test_taxonomy_child_conflicts_with_parent_category_allergy():
    assert run(allergies=[allergy("tree_nut", "confirmed")], ingredients=[ing("almond", "Almond")], graph=[rel("almond", "tree_nut", "is_a")]).classification == "UNSAFE"


def test_generic_category_ingredient_warns_for_specific_allergen():
    r = run(allergies=[allergy("almond", "confirmed")], ingredients=[ing("tree_nut", "Tree nuts")], graph=[rel("almond", "tree_nut", "is_a")])
    assert r.classification == "WARNING" and "possible_allergen_exposure" in cats(r)


def test_allergen_declared_in_cross_contact_via_graph():
    r = run(allergies=[PEANUT], reviewed=False, cross_contact=[{"allergen_ingredient_id": "pb", "risk_level": "confirmed", "is_verified": True}],
            graph=[rel("pb", "peanut", "derived_from")])
    assert r.classification == "UNSAFE" and "cross_contact_conflict" in cats(r)


def test_cross_contact_possible_risk_is_a_warning_not_silent():
    r = run(allergies=[PEANUT], reviewed=False, cross_contact=[{"allergen_ingredient_id": "peanut", "risk_level": "possible", "is_verified": True}])
    assert r.classification == "WARNING" and "cross_contact_possible" in cats(r)


def test_cross_contact_none_verified_passes_and_missing_declarations_warn():
    assert run(allergies=[PEANUT], reviewed=False, cross_contact=[{"allergen_ingredient_id": "peanut", "risk_level": "none", "is_verified": True}]).classification == "SAFE"
    assert run(allergies=[PEANUT], reviewed=False).classification == "WARNING"


def test_empty_recipe_never_safe():
    r = run(ingredients=[])
    assert r.classification == "WARNING" and "empty_recipe" in cats(r)


def test_missing_quantity_never_safe():
    assert run(ingredients=[ing("rice", qty=0)]).classification == "WARNING"


@pytest.mark.parametrize("status", ["unknown", "incomplete", "nka", "", "KNOWN"])
def test_unknown_or_mistyped_allergy_status_never_safe(status):
    assert run(status=status).classification == "WARNING"


def test_allergy_status_contradictions_are_flagged():
    assert "inconsistent_allergy_documentation" in cats(run(allergies=[PEANUT], status="no_known_allergy"))
    assert "inconsistent_allergy_documentation" in cats(run(allergies=[], status="known_allergies"))


def test_unverified_ingredient_and_unknown_identity_warn():
    assert run(ingredients=[ing("rice", verified=False)]).classification == "WARNING"
    r = run(ingredients=[{"name": "mystery", "quantity": 5, "unit": "g"}])
    assert r.classification == "WARNING" and "unverified_ingredient_identity" in cats(r)


def test_allergy_without_registry_link_warns_and_notes_name_equality():
    r = run(allergies=[allergy(None, "confirmed", name="Rice")], ingredients=[ing("rice", "Rice")])
    assert r.classification == "WARNING" and any("same name" in f.explanation for f in r.findings)


def test_cycle_in_graph_is_reported_and_blocks_safe():
    r = run(graph=[rel("rice", "x", "contains"), rel("x", "rice", "contains")])
    assert r.classification == "WARNING" and "ingredient_graph_cycle" in cats(r)


def test_profile_incomplete_blocks_safe():
    assert run(profile_complete=False).classification == "WARNING"


def test_unverified_allergy_profile_never_clears_a_meal():
    r = run(profile_verified=False)
    assert r.classification == "WARNING" and "allergy_profile_unverified" in cats(r)
    assert any(c.id == "allergy_documentation" and not c.passed for c in r.mandatory_checks)


def test_unverified_profile_does_not_hide_a_confirmed_conflict():
    assert run(profile_verified=False, allergies=[PEANUT], ingredients=[ing("peanut")]).classification == "UNSAFE"


def test_technical_failure_is_never_safe(monkeypatch):
    import verification_service.engine.orchestrator as orch
    monkeypatch.setattr(orch, "evaluate_allergies", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db down")))
    assert VerificationOrchestrator().run(request()).classification == "FAILED"


def test_stage_failure_after_findings_still_failed(monkeypatch):
    import verification_service.engine.orchestrator as orch
    monkeypatch.setattr(orch, "evaluate_nutrition", lambda **k: (_ for _ in ()).throw(ValueError("x")))
    assert VerificationOrchestrator().run(request(allergies=[PEANUT], ingredients=[ing("peanut")])).classification == "FAILED"


LOW_NA = {"op": "LTE", "args": [{"var": "nutrients.sodium_mg.value"}, 600]}
CON = [{"constraint_id": "c1", "name": "Low sodium", "scope": "per_meal", "severity": "critical", "expression": LOW_NA}]


def test_constraint_met_is_safe():
    assert run(constraints=CON).classification == "SAFE"


def test_constraint_violated_critical_is_unsafe():
    nut = {"overall_status": "VERIFIED", "nutrients": {"sodium_mg": {"value": 900.0, "status": "VERIFIED"}}}
    r = run(constraints=CON, nutrition=nut)
    assert r.classification == "UNSAFE" and "therapeutic_diet_violation" in cats(r)


def test_constraint_with_missing_value_is_warning_not_unsafe_not_safe():
    r = run(constraints=CON, nutrition={"overall_status": "INCOMPLETE", "nutrients": {}})
    assert r.classification == "WARNING" and "therapeutic_diet_unverifiable" in cats(r)


def test_incomplete_total_with_lower_bound_over_limit_is_proven_violation():
    nut = {"overall_status": "INCOMPLETE", "nutrients": {"sodium_mg": {"value": None, "lower_bound": 800.0, "status": "INCOMPLETE"}}}
    assert run(constraints=CON, nutrition=nut).classification == "UNSAFE"


def test_warning_severity_constraint_violation_is_warning():
    c = copy.deepcopy(CON); c[0]["severity"] = "warning"
    nut = {"overall_status": "VERIFIED", "nutrients": {"sodium_mg": {"value": 900.0, "status": "VERIFIED"}}}
    assert run(constraints=c, nutrition=nut).classification == "WARNING"


def test_daily_scope_constraint_not_judged_on_one_meal():
    c = copy.deepcopy(CON); c[0]["scope"] = "daily"
    nut = {"overall_status": "VERIFIED", "nutrients": {"sodium_mg": {"value": 900.0, "status": "VERIFIED"}}}
    assert run(constraints=c, nutrition=nut).classification == "SAFE"


def test_malformed_constraint_is_warning_never_silent_pass():
    c = [{"constraint_id": "c9", "name": "broken", "scope": "per_meal", "severity": "critical", "expression": {"op": "NOPE"}}]
    r = run(constraints=c)
    assert r.classification == "WARNING" and "rule_configuration_error" in cats(r)


def test_estimated_nutrition_is_warning():
    assert run(nutrition={"overall_status": "ESTIMATED", "nutrients": {"sodium_mg": {"value": 100.0, "status": "ESTIMATED"}}}).classification == "WARNING"


def test_nutrition_quality_flag_is_warning():
    assert "nutrition_data_quality" in cats(run(nutrition={"overall_status": "VERIFIED", "nutrients": {}, "quality_flags": ["energy looks like kJ"]}))


def test_per_meal_target_max_violation_is_warning():
    r = run(targets=[{"nutrient_code": "sodium_mg", "max_value": 200, "period": "per_meal"}])
    assert r.classification == "WARNING" and "nutritional_target_deviation" in cats(r)


def test_unapproved_target_is_advisory_info_only():
    r = run(targets=[{"nutrient_code": "sodium_mg", "max_value": 200, "period": "per_meal", "is_approved": False}])
    assert r.classification == "SAFE" and any(f.severity == "info" for f in r.findings)


def test_single_meal_over_daily_cap_is_flagged():
    assert "nutritional_target_deviation" in cats(run(targets=[{"nutrient_code": "sodium_mg", "max_value": 100, "period": "daily"}]))


def test_ingredient_prohibition_catches_validated_derivative():
    res = [{"id": "r1", "restriction_type": "ingredient", "target_key": "gluten", "operator": "prohibit", "is_critical": True}]
    assert run(restrictions=res, ingredients=[ing("flour", "Wheat flour")], graph=[rel("flour", "gl", "contains")], names={"gl": "Gluten"}).classification == "UNSAFE"


def test_ingredient_prohibition_possible_link_is_warning():
    res = [{"id": "r1", "restriction_type": "ingredient", "target_key": "gluten", "operator": "prohibit", "is_critical": True}]
    assert run(restrictions=res, ingredients=[ing("flour", "Oats")], graph=[rel("flour", "gl", "may_contain")], names={"gl": "Gluten"}).classification == "WARNING"


def test_nutrient_restriction_is_checked_correctly_both_directions():
    res = [{"id": "r2", "restriction_type": "nutrient", "target_key": "sodium_mg", "operator": "limit", "value": {"max": 200}, "is_critical": True}]
    assert run(restrictions=res).classification == "UNSAFE"
    res[0]["value"] = {"max": 1000}
    assert run(restrictions=res).classification == "SAFE"


def test_absent_target_no_longer_counts_as_violation():
    """Regression: v1 flagged a non-ingredient restriction as violated when its target was NOT in the meal."""
    res = [{"id": "r3", "restriction_type": "nutrient", "target_key": "sugar_g", "operator": "prohibit", "is_critical": True, "value": {"max": 30}}]
    nut = {"overall_status": "VERIFIED", "nutrients": {"sugar_g": {"value": 5.0, "status": "VERIFIED"}}}
    assert run(restrictions=res, nutrition=nut).classification == "SAFE"


def test_texture_restriction():
    res = [{"id": "r4", "restriction_type": "texture", "target_key": "texture", "operator": "require", "value": {"allowed": ["pureed"]}}]
    assert run(restrictions=res, texture="solid").classification == "WARNING"
    assert run(restrictions=res, texture="pureed").classification == "SAFE"
    assert run(restrictions=res, texture=None).classification == "WARNING"


def test_condition_without_rule_implies_nothing():
    r = run(conditions=[{"condition_code": "T2D", "condition_name": "Type 2 diabetes"}])
    assert r.classification == "SAFE" and any(t["result"] == "NO_RULE" for t in r.rule_traces)


def test_condition_with_attached_rule_is_evaluated():
    rule = {"op": "LTE", "args": [{"var": "nutrients.energy_kcal.value"}, 300]}
    assert run(conditions=[{"condition_code": "X", "condition_name": "X", "rule_expression": rule, "rule_severity": "critical"}]).classification == "UNSAFE"
