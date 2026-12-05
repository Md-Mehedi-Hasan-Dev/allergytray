from verification_service.engine.graph import compute_exposure, edges_from_payload, describe_path
from verification_service.tests.helpers import rel


def expo(edges, starts, names=None, depth=12):
    return compute_exposure(starts, edges_from_payload(edges), names or {}, depth)


def test_multi_hop_definitive_path_with_provenance():
    e = expo([rel("sauce", "pb", "contains"), rel("pb", "peanut", "derived_from")], ["sauce"], {"sauce": "Satay sauce", "pb": "Peanut butter", "peanut": "Peanut"})
    r = e.reach("sauce", "peanut")
    assert r.strength == "definitive" and r.depth == 2
    assert describe_path(e, "sauce", r.path) == "Satay sauce -[contains]-> Peanut butter -[derived_from]-> Peanut"


def test_one_weak_edge_makes_the_whole_path_possible():
    e = expo([rel("a", "b", "contains"), rel("b", "c", "may_contain", validated=True)], ["a"])
    assert e.reach("a", "b").strength == "definitive" and e.reach("a", "c").strength == "possible"


def test_unvalidated_edge_is_possible_not_definitive():
    assert expo([rel("a", "b", "derived_from", validated=False)], ["a"]).reach("a", "b").strength == "possible"


def test_definitive_wins_over_possible_when_both_paths_exist():
    assert expo([rel("a", "b", "may_contain"), rel("a", "x", "contains"), rel("x", "b", "contains")], ["a"]).reach("a", "b").strength == "definitive"


def test_cycles_terminate_and_are_reported():
    e = expo([rel("a", "b", "contains"), rel("b", "c", "contains"), rel("c", "a", "contains")], ["a"])
    assert e.reach("a", "c").strength == "definitive" and e.cycles


def test_depth_limit_truncates_and_flags():
    e = expo([rel(f"n{i}", f"n{i+1}", "contains") for i in range(10)], ["n0"], depth=3)
    assert e.reach("n0", "n3") is not None and e.reach("n0", "n4") is None and e.truncated


def test_is_a_taxonomy_edge():
    assert expo([rel("almond", "tree_nut", "is_a")], ["almond"]).reach("almond", "tree_nut").strength == "definitive"


def test_direction_matters():
    assert expo([rel("pb", "peanut", "derived_from")], ["peanut"]).reach("peanut", "pb") is None
