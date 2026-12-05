import pytest

from apps.therapeutic_diets.rule_interpreter import evaluate_expression


def test_rule_interpreter_and_comparators():
    expr = {
        "op": "AND",
        "args": [
            {"op": "LTE", "args": [{"var": "nutrients.sodium_mg.value"}, 2000]},
            {"op": "NOT_IN", "args": ["gluten", {"var": "ingredient_ids"}]},
        ],
    }
    assert evaluate_expression(
        expr,
        {"nutrients": {"sodium_mg": {"value": 1500}}, "ingredient_ids": ["rice"]},
    )
    assert not evaluate_expression(
        expr,
        {"nutrients": {"sodium_mg": {"value": 2500}}, "ingredient_ids": ["rice"]},
    )


def test_missing_numeric_fails_restriction_pass():
    expr = {"op": "LTE", "args": [{"var": "nutrients.sodium_mg.value"}, 2000]}
    # Missing value must not silently pass as compliant
    assert evaluate_expression(expr, {"nutrients": {}}) is False
