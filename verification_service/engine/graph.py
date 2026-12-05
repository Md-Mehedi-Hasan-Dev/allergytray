"""Ingredient relationship graph: transitive closure with evidence paths.

Edges point from a composite ingredient to what it is made of or derived from:
    Satay sauce --contains--> Peanut butter --derived_from--> Peanut      Almond --is_a--> Tree nut (taxonomy)
Two strengths of reachability are kept apart:
  definitive  every edge is strong (contains / derived_from / confirmed_allergenic_component / is_a) AND clinically
              validated -> may produce UNSAFE
  possible    at least one edge is unvalidated or weak (may_contain / shared equipment / possible cross-contact)
              -> WARNING, never silent, never SAFE
Breadth-first search with a visited set (cycles cannot loop), a depth limit, and explicit reporting of cycles and truncation.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Set

STRONG_TYPES = {"contains", "derived_from", "confirmed_allergenic_component", "is_a"}
WEAK_TYPES = {"may_contain", "shared_manufacturing_equipment", "possible_cross_contact"}


@dataclass(frozen=True)
class Edge:
    source: str
    target: str
    type: str
    validated: bool = False
    definitive: bool = False
    provenance: str = ""

    @property
    def strong(self) -> bool:
        return self.type in STRONG_TYPES and self.validated and self.definitive


@dataclass
class Reach:
    target: str
    strength: str            # "definitive" | "possible"
    depth: int
    path: List[Edge] = field(default_factory=list)


@dataclass
class Closure:
    start: str
    reach: Dict[str, Reach] = field(default_factory=dict)
    cycles: List[List[str]] = field(default_factory=list)
    truncated: bool = False

    def definitive_ids(self) -> Set[str]:
        return {k for k, r in self.reach.items() if r.strength == "definitive"}

    def possible_ids(self) -> Set[str]:
        return {k for k, r in self.reach.items() if r.strength == "possible"}


def edges_from_payload(relationships: Iterable[Dict[str, Any]], allergen_components: Iterable[Dict[str, Any]] = ()) -> List[Edge]:
    edges: List[Edge] = []
    for rel in relationships or []:
        src, dst = rel.get("source_ingredient_id"), rel.get("target_ingredient_id")
        if not src or not dst:
            continue
        edges.append(Edge(str(src), str(dst), str(rel.get("relationship_type") or ""), bool(rel.get("is_clinically_validated")),
                          bool(rel.get("creates_definitive_allergy_conflict")), str(rel.get("provenance") or "")))
    for ac in allergen_components or []:
        src, dst = ac.get("ingredient_id"), ac.get("allergen_ingredient_id")
        if not src or not dst:
            continue
        ok = bool(ac.get("is_confirmed"))
        edges.append(Edge(str(src), str(dst), "confirmed_allergenic_component", ok, ok, "ingredient_allergen_components"))
    return edges


def adjacency(edges: Iterable[Edge]) -> Dict[str, List[Edge]]:
    adj: Dict[str, List[Edge]] = {}
    for e in edges:
        adj.setdefault(e.source, []).append(e)
    return adj


def _bfs(start: str, adj: Dict[str, List[Edge]], max_depth: int, strong_only: bool):
    visited = {start}
    depth_of = {start: 0}
    via: Dict[str, Edge] = {}
    parent: Dict[str, str] = {}
    cycles: List[List[str]] = []
    truncated = False
    queue = deque([start])
    while queue:
        node = queue.popleft()
        depth = depth_of[node]
        for e in adj.get(node, []):
            if strong_only and not e.strong:
                continue
            if depth >= max_depth:
                truncated = True
                continue
            if e.target in visited:
                if _on_path_to(node, e.target, parent):
                    cyc = _cycle_nodes(node, e.target, parent)
                    if cyc not in cycles:
                        cycles.append(cyc)
                continue
            visited.add(e.target)
            depth_of[e.target] = depth + 1
            via[e.target] = e
            parent[e.target] = node
            queue.append(e.target)
    return via, parent, depth_of, cycles, truncated


def _on_path_to(node: str, ancestor: str, parent: Dict[str, str]) -> bool:
    cur: Optional[str] = node
    while cur is not None:
        if cur == ancestor:
            return True
        cur = parent.get(cur)
    return False


def _cycle_nodes(node: str, ancestor: str, parent: Dict[str, str]) -> List[str]:
    chain = [node]
    cur = node
    while cur != ancestor and cur in parent:
        cur = parent[cur]
        chain.append(cur)
    chain.reverse()
    chain.append(chain[0])
    return chain


def _path(target: str, via: Dict[str, Edge], parent: Dict[str, str]) -> List[Edge]:
    out: List[Edge] = []
    cur = target
    while cur in via:
        out.append(via[cur])
        cur = parent[cur]
    out.reverse()
    return out


def closure(start: str, adj: Dict[str, List[Edge]], max_depth: int = 12) -> Closure:
    start = str(start)
    result = Closure(start=start)
    via_s, parent_s, depth_s, _cs, trunc_s = _bfs(start, adj, max_depth, strong_only=True)
    for node, d in depth_s.items():
        if node != start:
            result.reach[node] = Reach(node, "definitive", d, _path(node, via_s, parent_s))
    via_a, parent_a, depth_a, cycles_a, trunc_a = _bfs(start, adj, max_depth, strong_only=False)
    for node, d in depth_a.items():
        if node != start and node not in result.reach:
            result.reach[node] = Reach(node, "possible", d, _path(node, via_a, parent_a))
    result.cycles = cycles_a
    result.truncated = trunc_a or trunc_s
    return result


@dataclass
class Exposure:
    closures: Dict[str, Closure]
    names: Dict[str, str]

    def name(self, ingredient_id: str) -> str:
        return self.names.get(str(ingredient_id), str(ingredient_id))

    def reach(self, start: str, target: str) -> Optional[Reach]:
        c = self.closures.get(str(start))
        return c.reach.get(str(target)) if c else None

    def all_reachable_ids(self, starts: Iterable[str], strength: Optional[str] = None) -> Set[str]:
        out: Set[str] = set()
        for s in starts:
            c = self.closures.get(str(s))
            if not c:
                continue
            out.add(str(s))
            for k, r in c.reach.items():
                if strength is None or r.strength == strength:
                    out.add(k)
        return out

    @property
    def cycles(self) -> List[List[str]]:
        seen: List[List[str]] = []
        for c in self.closures.values():
            for cyc in c.cycles:
                if cyc not in seen:
                    seen.append(cyc)
        return seen

    @property
    def truncated(self) -> bool:
        return any(c.truncated for c in self.closures.values())


def compute_exposure(starts: Iterable[str], edges: Iterable[Edge], names: Optional[Dict[str, str]] = None, max_depth: int = 12) -> Exposure:
    adj = adjacency(edges)
    closures = {str(s): closure(str(s), adj, max_depth) for s in dict.fromkeys(str(x) for x in starts if x)}
    return Exposure(closures=closures, names={str(k): v for k, v in (names or {}).items()})


def describe_path(exposure: Exposure, start: str, path: List[Edge]) -> str:
    """'Satay sauce -[contains]-> Peanut butter -[derived_from]-> Peanut'"""
    if not path:
        return exposure.name(start)
    parts = [exposure.name(start)]
    for e in path:
        flag = " (unvalidated)" if (e.type in STRONG_TYPES and not e.validated) else ""
        parts.append(f"-[{e.type}{flag}]-> {exposure.name(e.target)}")
    return " ".join(parts)
