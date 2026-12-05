"""Restricted rule interpreter with three-valued (Kleene) logic.

Three honest outcomes for a rule such as "sodium <= 600 mg":
    TRUE     the data prove compliance
    FALSE    the data prove a violation
    UNKNOWN  data are missing/incomplete, so neither can be proven
Two-valued interpreters collapse UNKNOWN into FALSE (false UNSAFE alarms) or TRUE (false SAFE). Here UNKNOWN can never
produce SAFE and never claims a confirmed violation: callers turn it into a WARNING that asks for more data.

Interval reasoning for incomplete nutrient totals: the nutrition calculator exposes `lower_bound` (sum of known figures).
Missing figures can only add, so for an upper limit lower_bound > max proves a violation even with missing data; for a
lower limit a partial sum proves nothing. Only a fixed operator set exists; expressions are JSON data, never code.
"""
from __future__ import annotations

import math
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

ALLOWED_OPS = {"AND", "OR", "NOT", "EQ", "NEQ", "GT", "GTE", "LT", "LTE", "BETWEEN", "IN", "NOT_IN"}
MAX_DEPTH = 12
MAX_NODES = 200
_INF = math.inf


class RuleConfigError(ValueError):
    """The stored expression is malformed (a configuration problem, not a patient problem)."""


class Tri(Enum):
    TRUE = "TRUE"
    FALSE = "FALSE"
    UNKNOWN = "UNKNOWN"

    def __and__(self, other: "Tri") -> "Tri":
        if self is Tri.FALSE or other is Tri.FALSE:
            return Tri.FALSE
        if self is Tri.UNKNOWN or other is Tri.UNKNOWN:
            return Tri.UNKNOWN
        return Tri.TRUE

    def __or__(self, other: "Tri") -> "Tri":
        if self is Tri.TRUE or other is Tri.TRUE:
            return Tri.TRUE
        if self is Tri.UNKNOWN or other is Tri.UNKNOWN:
            return Tri.UNKNOWN
        return Tri.FALSE

    def __invert__(self) -> "Tri":
        if self is Tri.TRUE:
            return Tri.FALSE
        if self is Tri.FALSE:
            return Tri.TRUE
        return Tri.UNKNOWN


class _Num:
    """A number known exactly (lo == hi) or only within [lo, hi]."""
    __slots__ = ("lo", "hi")

    def __init__(self, lo: float, hi: float) -> None:
        self.lo, self.hi = lo, hi

    @property
    def exact(self) -> bool:
        return self.lo == self.hi

    def __repr__(self) -> str:  # pragma: no cover
        return f"{self.lo}" if self.exact else f"[{self.lo}, {self.hi if self.hi != _INF else 'inf'}]"


def _lookup(path: str, ctx: Dict[str, Any]) -> Tuple[Any, Optional[Dict[str, Any]]]:
    cur: Any = ctx
    parent: Optional[Dict[str, Any]] = None
    for part in str(path).split("."):
        if isinstance(cur, dict):
            parent = cur
            cur = cur.get(part)
        else:
            return None, None
    return cur, parent


def _to_float(v: Any) -> Optional[float]:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v)
        except ValueError:
            return None
    return None


class _Evaluator:
    def __init__(self, ctx: Dict[str, Any]) -> None:
        self.ctx = ctx
        self.nodes = 0
        self.trace: List[str] = []

    def _operand(self, operand: Any) -> Any:
        if isinstance(operand, dict) and "var" in operand:
            value, parent = _lookup(operand["var"], self.ctx)
            if value is None and parent is not None and str(operand["var"]).endswith(".value"):
                lo, hi = _to_float(parent.get("lower_bound")), _to_float(parent.get("upper_bound"))
                if lo is not None or hi is not None:
                    return _Num(lo if lo is not None else -_INF, hi if hi is not None else _INF)
            return value
        if isinstance(operand, dict) and "op" in operand:
            return self.eval(operand, depth=1)
        return operand

    def _num(self, operand: Any) -> Optional[_Num]:
        v = self._operand(operand)
        if isinstance(v, _Num):
            return v
        f = _to_float(v)
        return None if f is None else _Num(f, f)

    def _tri(self, operand: Any, depth: int) -> Tri:
        if isinstance(operand, dict) and "op" in operand:
            return self.eval(operand, depth)
        v = self._operand(operand)
        if isinstance(v, Tri):
            return v
        if v is None:
            return Tri.UNKNOWN
        return Tri.TRUE if bool(v) else Tri.FALSE

    def eval(self, expr: Any, depth: int = 0) -> Tri:
        self.nodes += 1
        if self.nodes > MAX_NODES or depth > MAX_DEPTH:
            raise RuleConfigError("Expression too large or too deeply nested")
        if not isinstance(expr, dict) or "op" not in expr:
            raise RuleConfigError("Expression must be an object with an 'op' key")
        op = str(expr["op"]).upper()
        if op not in ALLOWED_OPS:
            raise RuleConfigError(f"Operator not allowed: {op}")
        args = expr.get("args", [])
        if not isinstance(args, list):
            raise RuleConfigError("'args' must be a list")

        if op in {"AND", "OR"}:
            if not args:
                raise RuleConfigError(f"{op} needs at least one argument")
            result = Tri.TRUE if op == "AND" else Tri.FALSE
            for a in args:
                t = self._tri(a, depth + 1)
                result = (result & t) if op == "AND" else (result | t)
            return result
        if op == "NOT":
            if len(args) != 1:
                raise RuleConfigError("NOT requires exactly one argument")
            return ~self._tri(args[0], depth + 1)
        if op == "BETWEEN":
            if len(args) != 3:
                raise RuleConfigError("BETWEEN requires 3 arguments (value, low, high)")
            x, lo, hi = (self._num(a) for a in args)
            if x is None or lo is None or hi is None:
                return self._log(op, args, Tri.UNKNOWN)
            return self._log(op, args, self._cmp("GTE", x, lo) & self._cmp("LTE", x, hi))
        if len(args) != 2:
            raise RuleConfigError(f"{op} requires exactly 2 arguments")
        if op in {"GT", "GTE", "LT", "LTE"}:
            a, b = self._num(args[0]), self._num(args[1])
            if a is None or b is None:
                return self._log(op, args, Tri.UNKNOWN)
            return self._log(op, args, self._cmp(op, a, b))

        left, right = self._operand(args[0]), self._operand(args[1])
        if op in {"EQ", "NEQ"}:
            if left is None or right is None:
                return self._log(op, args, Tri.UNKNOWN)
            if isinstance(left, _Num) or isinstance(right, _Num):
                a, b = self._num(args[0]), self._num(args[1])
                if a is None or b is None or not (a.exact and b.exact):
                    return self._log(op, args, Tri.UNKNOWN)
                eq = a.lo == b.lo
            else:
                fl, fr = _to_float(left), _to_float(right)
                eq = (fl == fr) if (fl is not None and fr is not None and not isinstance(left, str) and not isinstance(right, str)) else left == right
            return self._log(op, args, Tri.TRUE if (eq if op == "EQ" else not eq) else Tri.FALSE)

        if left is None or right is None:   # IN / NOT_IN
            return self._log(op, args, Tri.UNKNOWN)
        if not isinstance(right, (list, tuple, set, frozenset)):
            raise RuleConfigError(f"{op} needs a list as its second argument")
        inside = left in right
        return self._log(op, args, Tri.TRUE if (inside if op == "IN" else not inside) else Tri.FALSE)

    @staticmethod
    def _cmp(op: str, a: _Num, b: _Num) -> Tri:
        if op == "GT":
            if a.lo > b.hi:
                return Tri.TRUE
            if a.hi <= b.lo:
                return Tri.FALSE
        elif op == "GTE":
            if a.lo >= b.hi:
                return Tri.TRUE
            if a.hi < b.lo:
                return Tri.FALSE
        elif op == "LT":
            if a.hi < b.lo:
                return Tri.TRUE
            if a.lo >= b.hi:
                return Tri.FALSE
        elif op == "LTE":
            if a.hi <= b.lo:
                return Tri.TRUE
            if a.lo > b.hi:
                return Tri.FALSE
        return Tri.UNKNOWN

    def _log(self, op: str, args: List[Any], result: Tri) -> Tri:
        def show(a: Any) -> str:
            if isinstance(a, dict) and "var" in a:
                return f"{a['var']}={self._operand(a)!r}"
            return repr(a)
        self.trace.append(f"{op}({', '.join(show(a) for a in args)}) -> {result.value}")
        return result


def evaluate(expr: Any, ctx: Dict[str, Any]) -> Tuple[Tri, List[str]]:
    ev = _Evaluator(ctx)
    result = ev.eval(expr)
    return result, ev.trace


def evaluate_safe(expr: Any, ctx: Dict[str, Any]) -> Tuple[Tri, List[str], Optional[str]]:
    """Like evaluate(), but a malformed expression yields (UNKNOWN, [], error)."""
    try:
        result, trace = evaluate(expr, ctx)
        return result, trace, None
    except RuleConfigError as exc:
        return Tri.UNKNOWN, [], str(exc)


def validate_expression(expr: Any) -> List[str]:
    """Static check used when a rule is saved. Returns a list of problems (empty = valid)."""
    problems: List[str] = []
    count = [0]

    def walk(node: Any, depth: int) -> None:
        count[0] += 1
        if count[0] > MAX_NODES:
            problems.append("Expression is too large")
            return
        if depth > MAX_DEPTH:
            problems.append("Expression is nested too deeply")
            return
        if isinstance(node, dict) and "var" in node:
            if not isinstance(node["var"], str) or not node["var"]:
                problems.append("'var' must be a non-empty string")
            return
        if not isinstance(node, dict):
            return
        if "op" not in node:
            problems.append("Object operand needs 'op' or 'var'")
            return
        op = str(node["op"]).upper()
        if op not in ALLOWED_OPS:
            problems.append(f"Operator not allowed: {op}")
            return
        args = node.get("args", [])
        if not isinstance(args, list):
            problems.append("'args' must be a list")
            return
        need = {"NOT": 1, "BETWEEN": 3}.get(op)
        if op in {"AND", "OR"}:
            if not args:
                problems.append(f"{op} needs at least one argument")
        elif need is not None:
            if len(args) != need:
                problems.append(f"{op} requires {need} argument(s)")
        elif len(args) != 2:
            problems.append(f"{op} requires 2 arguments")
        for a in args:
            walk(a, depth + 1)

    walk(expr, 0)
    return problems
