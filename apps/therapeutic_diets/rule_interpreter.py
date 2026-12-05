"""Thin Django-side wrapper around the engine's three-valued rule interpreter (one implementation, not two)."""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

from verification_service.engine.rules import RuleConfigError, Tri, evaluate, evaluate_safe, validate_expression  # noqa: F401


class RuleEvaluationError(RuleConfigError):
    pass


def evaluate_tri(expr: Dict[str, Any], context: Dict[str, Any]) -> Tuple[Tri, List[str]]:
    return evaluate(expr, context)


def evaluate_expression(expr: Dict[str, Any], context: Dict[str, Any]) -> bool:
    """Backward-compatible boolean: True ONLY when compliance is proven. UNKNOWN is not a pass."""
    return evaluate(expr, context)[0] is Tri.TRUE
