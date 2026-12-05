"""Ingredient relationship traversal helpers (DFS/BFS + cycle detection).

Only clinically validated relationships with creates_definitive_allergy_conflict
may produce definitive allergy conflicts.
"""
from __future__ import annotations

from collections import deque
from typing import Iterable

from django.conf import settings
from django.db import connection

from apps.ingredients.models import IngredientRelationship, RelationshipType


def max_depth() -> int:
    return int(getattr(settings, "INGREDIENT_GRAPH_MAX_DEPTH", 12))


def get_outgoing(ingredient_id, relationship_types: Iterable[str] | None = None):
    qs = IngredientRelationship.objects.filter(
        source_ingredient_id=ingredient_id,
        is_active=True,
    )
    if relationship_types:
        qs = qs.filter(relationship_type__in=list(relationship_types))
    return qs.select_related("target_ingredient")


def bfs_traverse(start_id, *, definitive_only: bool = False, depth_limit: int | None = None) -> list[dict]:
    depth_limit = depth_limit if depth_limit is not None else max_depth()
    visited = {str(start_id)}
    queue = deque([(str(start_id), 0, None, None)])
    results: list[dict] = []
    while queue:
        current, depth, via_rel, via_type = queue.popleft()
        if depth > 0:
            results.append(
                {
                    "ingredient_id": current,
                    "depth": depth,
                    "via_relationship_id": via_rel,
                    "via_relationship_type": via_type,
                }
            )
        if depth >= depth_limit:
            continue
        rels = IngredientRelationship.objects.filter(source_ingredient_id=current, is_active=True)
        if definitive_only:
            rels = rels.filter(
                is_clinically_validated=True,
                creates_definitive_allergy_conflict=True,
            )
        for rel in rels:
            tid = str(rel.target_ingredient_id)
            if tid in visited:
                continue
            visited.add(tid)
            queue.append((tid, depth + 1, str(rel.id), rel.relationship_type))
    return results


def dfs_has_cycle(start_id, depth_limit: int | None = None) -> bool:
    depth_limit = depth_limit if depth_limit is not None else max_depth()
    stack = [(str(start_id), 0, set())]
    while stack:
        current, depth, path = stack.pop()
        if current in path:
            return True
        if depth >= depth_limit:
            continue
        new_path = set(path)
        new_path.add(current)
        for rel in IngredientRelationship.objects.filter(source_ingredient_id=current, is_active=True):
            stack.append((str(rel.target_ingredient_id), depth + 1, new_path))
    return False


def recursive_cte_descendants(start_id, depth_limit: int | None = None) -> list[dict]:
    """PostgreSQL recursive CTE for relationship traversal.

    Falls back to BFS on non-PostgreSQL backends (e.g. sqlite tests).
    """
    depth_limit = depth_limit if depth_limit is not None else max_depth()
    if connection.vendor != "postgresql":
        return bfs_traverse(start_id, depth_limit=depth_limit)

    sql = """
    WITH RECURSIVE walk AS (
        SELECT
            r.target_ingredient_id AS ingredient_id,
            r.id AS via_relationship_id,
            r.relationship_type AS via_relationship_type,
            1 AS depth,
            ARRAY[r.source_ingredient_id, r.target_ingredient_id] AS path
        FROM ingredient_relationships r
        WHERE r.source_ingredient_id = %s
          AND r.is_active = TRUE
        UNION ALL
        SELECT
            r.target_ingredient_id,
            r.id,
            r.relationship_type,
            w.depth + 1,
            w.path || r.target_ingredient_id
        FROM ingredient_relationships r
        JOIN walk w ON r.source_ingredient_id = w.ingredient_id
        WHERE r.is_active = TRUE
          AND w.depth < %s
          AND NOT r.target_ingredient_id = ANY(w.path)
    )
    SELECT ingredient_id::text, depth, via_relationship_id::text, via_relationship_type
    FROM walk
    ORDER BY depth;
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, [str(start_id), depth_limit])
        rows = cursor.fetchall()
    return [
        {
            "ingredient_id": r[0],
            "depth": r[1],
            "via_relationship_id": r[2],
            "via_relationship_type": r[3],
        }
        for r in rows
    ]


DEFINITIVE_TYPES = {
    RelationshipType.CONTAINS,
    RelationshipType.DERIVED_FROM,
    RelationshipType.CONFIRMED_ALLERGENIC_COMPONENT,
}
