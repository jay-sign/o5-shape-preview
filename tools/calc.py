"""Pure arithmetic evaluator. No I/O, no names except math, no attribute access."""
from __future__ import annotations

import ast
import math
import operator as op

_BIN = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
        ast.FloorDiv: op.floordiv, ast.Mod: op.mod, ast.Pow: op.pow}
_UNARY = {ast.UAdd: op.pos, ast.USub: op.neg}
_FUNCS = {n: getattr(math, n) for n in (
    "sqrt", "exp", "log", "log10", "log2", "sin", "cos", "tan", "asin", "acos", "atan",
    "atan2", "sinh", "cosh", "tanh", "floor", "ceil", "factorial", "comb", "perm", "hypot",
    "degrees", "radians", "gcd")}
_FUNCS.update({"abs": abs, "round": round, "min": min, "max": max, "sum": sum})
_CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau}
_MAX_POW = 10_000
_MAX_BITS = 100_000          # largest integer result we compute (about 30,000 digits)
_MAX_COMBINATORIAL = 5_000   # factorial / comb / perm arguments above this take unbounded time


def _check_size(value):
    if isinstance(value, int) and value.bit_length() > _MAX_BITS:
        raise ValueError("result too large")
    return value


def _eval(node: ast.AST):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.Name) and node.id in _CONSTS:
        return _CONSTS[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
        a, b = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow):
            if abs(b) > _MAX_POW:
                raise ValueError("exponent too large")
            if isinstance(a, int) and isinstance(b, int) and b > 0 and a.bit_length() * b > _MAX_BITS:
                raise ValueError("result too large")
        return _check_size(_BIN[type(node.op)](a, b))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_eval(node.operand))
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_eval(x) for x in node.elts]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS and not node.keywords:
        args = [_eval(a) for a in node.args]
        if node.func.id in {"factorial", "comb", "perm"} and any(isinstance(a, int) and abs(a) > _MAX_COMBINATORIAL for a in args):
            raise ValueError(f"{node.func.id} arguments are limited to {_MAX_COMBINATORIAL}")
        return _check_size(_FUNCS[node.func.id](*args))
    raise ValueError("unsupported expression")


def calculate(expression: str) -> str:
    """Evaluate an arithmetic expression and return the result as text."""
    if not isinstance(expression, str) or not expression.strip() or len(expression) > 500:
        return "Error: provide a non-empty arithmetic expression (max 500 characters)."
    try:
        return repr(_eval(ast.parse(expression.strip(), mode="eval").body))
    except ZeroDivisionError:
        return "Error: division by zero."
    except (ValueError, SyntaxError, TypeError, OverflowError) as exc:
        return f"Error: {exc}. Only arithmetic and math functions are allowed; for anything else write a script and use run_script."
