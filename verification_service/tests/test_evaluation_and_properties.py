import random

from verification_service.engine.orchestrator import VerificationOrchestrator
from verification_service.evaluation.__main__ import RANK, evaluate
from verification_service.tests.helpers import allergy, ing, rel, request, run


def test_zero_false_safe_and_full_unsafe_recall():
    out = evaluate()
    assert out["false_safe_count"] == 0 and out["unsafe_recall"] == 1.0 and out["non_safe_recall"] == 1.0
    assert out["never_safe_violations"] == 0 and out["under_classified"] == 0


def test_engine_agrees_exactly_with_the_specification_oracle():
    assert evaluate()["mismatches"] == []


def test_monotonicity_adding_a_conflicting_ingredient_never_improves_the_verdict():
    rng = random.Random(7)
    pool = [ing(f"i{k}", f"Ing {k}") for k in range(6)]
    for _ in range(60):
        base = rng.sample(pool, rng.randint(1, 4))
        allergies = [allergy("i0", rng.choice(["confirmed", "suspected", "unverified"]))]
        before = run(allergies=allergies, ingredients=base).classification
        after = run(allergies=allergies, ingredients=base + [ing("i0", "Ing 0")]).classification
        assert RANK[after] >= RANK[before]


def test_ingredient_order_does_not_change_the_verdict():
    rng = random.Random(3)
    ings = [ing("a"), ing("b"), ing("x", "Composite"), ing("c")]
    graph = [rel("x", "m", "contains"), rel("m", "A", "derived_from")]
    base = run(allergies=[allergy("A")], ingredients=ings, graph=graph).classification
    for _ in range(20):
        rng.shuffle(ings)
        assert run(allergies=[allergy("A")], ingredients=ings, graph=graph).classification == base


def test_graph_edge_order_does_not_change_the_verdict():
    graph = [rel("x", "m", "contains"), rel("m", "A", "derived_from"), rel("x", "q", "may_contain")]
    a = run(allergies=[allergy("A")], ingredients=[ing("x")], graph=graph).classification
    b = run(allergies=[allergy("A")], ingredients=[ing("x")], graph=list(reversed(graph))).classification
    assert a == b == "UNSAFE"


def test_removing_a_validation_never_makes_a_conflict_safer():
    v = run(allergies=[allergy("A")], ingredients=[ing("x")], graph=[rel("x", "A", "contains")]).classification
    u = run(allergies=[allergy("A")], ingredients=[ing("x")], graph=[rel("x", "A", "contains", validated=False)]).classification
    assert v == "UNSAFE" and u == "WARNING"


def test_random_noise_inputs_never_crash_into_safe():
    rng = random.Random(11)
    for _ in range(50):
        status = rng.choice(["known_allergies", "no_known_allergy", "unknown", "", "x"])
        ingredients = rng.choice([[], [ing("a")], [ing("a"), {"name": "no id"}], [ing("a", qty=-1)]])
        r = VerificationOrchestrator().run(request(status=status, ingredients=ingredients, allergies=rng.choice([[], [allergy("a")], [allergy(None)]])))
        if r.classification == "SAFE":
            assert status == "no_known_allergy" and ingredients == [ing("a")] and not r.findings
