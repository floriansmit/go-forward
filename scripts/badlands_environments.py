"""Cellwise environment rules and restricted arithmetic on model properties."""

import ast
import operator
import re
import numpy as np

MISSING = -1.0e30
OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
COMPARE = {
    "at least": np.greater_equal,
    "below": np.less,
    "at most": np.less_equal,
    "above": np.greater,
}


def expression(formula, fields, shape):
    try:
        tree = ast.parse(formula.strip(), mode="eval")
    except (SyntaxError, ValueError) as exc:
        raise ValueError(
            "Enter an arithmetic expression using the property keywords."
        ) from exc
    if len(list(ast.walk(tree))) > 80:
        raise ValueError("Use a shorter formula.")

    def calculate(node):
        if isinstance(node, ast.Name) and node.id in fields:
            return fields[node.id]
        if isinstance(node, ast.Constant) and type(node.value) in (float, int):
            return np.float64(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in OPS:
            return OPS[type(node.op)](calculate(node.left), calculate(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            return calculate(node.operand) * (
                1 if isinstance(node.op, ast.UAdd) else -1
            )
        raise ValueError("Use listed properties, numbers, parentheses and + − * /.")

    with np.errstate(all="ignore"):
        result = np.broadcast_to(np.asarray(calculate(tree.body), float), shape)
    return np.where(np.isfinite(result), result, np.nan)


def environments(props, active, rules, fallback):
    result = np.full(active.shape, fallback["code"], dtype=int)
    definitions = {}
    remaining = active.copy()
    for r in [*rules, fallback]:
        code = r["code"]
        if (
            not r["name"].strip()
            or code <= 0
            or str(code) in definitions
            or r["name"] in [v["name"] for v in definitions.values()]
        ):
            raise ValueError("Give each environment a distinct name and positive code.")
        if not re.fullmatch(r"#[a-fA-F0-9]{6}", r["color"]):
            raise ValueError("Choose a colour for every environment.")
        definitions[str(code)] = {"name": r["name"], "color": r["color"]}
    for r in rules:
        tests = []
        for c in r["conditions"]:
            a = props[c["field"]]
            tests.append(np.isfinite(a) & COMPARE[c["operator"]](a, c["value"]))
        if not tests:
            raise ValueError("Add a condition to each environment.")
        match = remaining & (
            np.logical_and.reduce(tests)
            if r["match"] == "All"
            else np.logical_or.reduce(tests)
        )
        result[match] = r["code"]
        remaining &= ~match
    return np.where(active, result, 0), definitions

def property_script(text, fields, shape):
    """Evaluate ordered GRDECL assignments using the facies calculator's arithmetic."""
    available = dict(fields)
    outputs = {}
    reserved = {"ACTNUM", "FACIES", "COORD", "ZCORN", "SPECGRID", "MAPAXES",
                "GRIDUNIT", "MAPUNITS", "INCLUDE", "END", "ECHO", "NOECHO"}
    for i, line in enumerate(text.splitlines(), 1):
        content = line.partition("#")[0].strip()
        if not content:
            continue
        name, sep, formula = content.partition("=")
        name = name.strip()
        if (not sep or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,7}", name)
                or name in available or name in reserved or name.startswith("BDL")):
            raise ValueError(f"Script line {i}: choose a unique uppercase property name of 1–8 characters outside the BDL namespace.")
        try:
            available[name] = expression(formula, available, shape)
        except ValueError as exc:
            raise ValueError(f"Script line {i} ({name}): {exc}") from exc
        outputs[name] = available[name]
    return outputs
