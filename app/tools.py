from __future__ import annotations

import ast
import operator
from typing import Callable

KB: dict[str, int | float] = {
    "price_widget": 25,
    "price_gadget": 40,
    "stock_widget": 120,
    "stock_gadget": 75,
    "employees_eng": 22,
    "employees_sales": 14,
    "salary_eng": 50000,
    "salary_sales": 35000,
    "tax_rate_percent": 18,
    "shipping_fee": 60,
}

_BIN_OPS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv,
}

_UNARY_OPS: dict[type[ast.unaryop], Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def lookup(key: str) -> str:
    cleaned = key.strip()
    if cleaned in KB:
        return str(KB[cleaned])
    valid = ", ".join(KB.keys())
    return f"error: unknown key '{cleaned}'. Valid keys: {valid}"


def _eval_node(node: ast.AST) -> float | int:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return node.value
        raise ValueError("only numeric constants are allowed")
    if isinstance(node, ast.UnaryOp):
        op_fn = _UNARY_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"unsupported unary operator: {type(node.op).__name__}")
        return op_fn(_eval_node(node.operand))
    if isinstance(node, ast.BinOp):
        op_fn = _BIN_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"unsupported operator: {type(node.op).__name__}")
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and right > 100:
            raise ValueError("exponent above 100 is not allowed")
        return op_fn(left, right)
    raise ValueError(f"disallowed expression node: {type(node).__name__}")


def _format_number(val: float | int) -> str:
    if isinstance(val, int):
        return str(val)
    rounded = round(val, 6)
    formatted = f"{rounded:.6f}".rstrip("0").rstrip(".")
    return "0" if formatted == "-0" else formatted


def calculator(expr: str) -> str:
    try:
        tree = ast.parse(expr.strip(), mode="eval")
        result = _eval_node(tree)
        return _format_number(result)
    except Exception as exc:
        return f"error: {exc}"


TOOLS: dict[str, Callable[[str], str]] = {
    "calculator": calculator,
    "lookup": lookup,
}
