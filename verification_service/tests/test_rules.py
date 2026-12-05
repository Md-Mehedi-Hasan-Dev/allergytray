import pytest

from verification_service.engine.rules import RuleConfigError, Tri, evaluate, evaluate_safe, validate_expression


def lte(var, n):
    return {"op": "LTE", "args": [{"var": var}, n]}


def test_kleene_tables():
    T, F, U = Tri.TRUE, Tri.FALSE, Tri.UNKNOWN
    assert (T & U) is U and (F & U) is F and (T | U) is T and (F | U) is U and ~U is U and ~T is F


def test_basic_comparators():
    ctx = {"n": {"na": {"value": 500}}}
    assert evaluate(lte("n.na.value", 600), ctx)[0] is Tri.TRUE
    assert evaluate(lte("n.na.value", 400), ctx)[0] is Tri.FALSE
    assert evaluate({"op": "BETWEEN", "args": [{"var": "n.na.value"}, 400, 600]}, ctx)[0] is Tri.TRUE
    assert evaluate({"op": "NEQ", "args": [{"var": "n.na.value"}, 500]}, ctx)[0] is Tri.FALSE


def test_missing_value_is_unknown_not_false_and_not_true():
    assert evaluate(lte("n.na.value", 600), {"n": {}})[0] is Tri.UNKNOWN
    assert evaluate(lte("n.na.value", 600), {"n": {"na": {"value": None}}})[0] is Tri.UNKNOWN


def test_lower_bound_proves_violation_of_upper_limit_but_not_lower_limit():
    ctx = {"n": {"na": {"value": None, "lower_bound": 700.0}}}
    assert evaluate(lte("n.na.value", 600), ctx)[0] is Tri.FALSE
    assert evaluate(lte("n.na.value", 800), ctx)[0] is Tri.UNKNOWN
    assert evaluate({"op": "GTE", "args": [{"var": "n.na.value"}, 100]}, ctx)[0] is Tri.TRUE
    ctx2 = {"n": {"p": {"value": None, "lower_bound": 5.0}}}
    assert evaluate({"op": "GTE", "args": [{"var": "n.p.value"}, 20]}, ctx2)[0] is Tri.UNKNOWN


def test_and_or_not_with_unknown():
    ctx = {"a": 1}
    assert evaluate({"op": "AND", "args": [lte("a", 5), lte("zz", 5)]}, ctx)[0] is Tri.UNKNOWN
    assert evaluate({"op": "AND", "args": [lte("a", 0), lte("zz", 5)]}, ctx)[0] is Tri.FALSE
    assert evaluate({"op": "OR", "args": [lte("a", 5), lte("zz", 5)]}, ctx)[0] is Tri.TRUE
    assert evaluate({"op": "NOT", "args": [lte("zz", 5)]}, ctx)[0] is Tri.UNKNOWN


def test_in_not_in():
    ctx = {"names": ["rice", "wheat"]}
    assert evaluate({"op": "IN", "args": ["wheat", {"var": "names"}]}, ctx)[0] is Tri.TRUE
    assert evaluate({"op": "NOT_IN", "args": ["soy", {"var": "names"}]}, ctx)[0] is Tri.TRUE
    assert evaluate({"op": "NOT_IN", "args": ["soy", {"var": "missing"}]}, ctx)[0] is Tri.UNKNOWN


@pytest.mark.parametrize("bad", [{"op": "EXEC", "args": []}, {"nope": 1}, {"op": "LTE", "args": [1]}, {"op": "NOT", "args": []},
                                 {"op": "AND", "args": []}, {"op": "BETWEEN", "args": [1, 2]}, {"op": "IN", "args": [1, 2]}, "string"])
def test_malformed_expressions_raise_and_safe_wrapper_returns_unknown(bad):
    with pytest.raises(RuleConfigError):
        evaluate(bad, {})
    result, _, err = evaluate_safe(bad, {})
    assert result is Tri.UNKNOWN and err


def test_validate_expression_reports_problems():
    assert validate_expression(lte("a", 1)) == []
    assert validate_expression({"op": "__import__", "args": []})
    assert validate_expression({"op": "NOT", "args": [{"op": "TRUE"}]})


def test_no_code_execution_surface():
    r, _, _ = evaluate_safe({"op": "EQ", "args": ["__import__('os').system('x')", "y"]}, {})
    assert r is Tri.FALSE
