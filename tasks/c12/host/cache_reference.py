"""Create and replay an independent Python control batch for the frozen-cache protocol."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import runpy

import sympy as sp

from .frozen import seal, verify
from .scbin import Node, decode, encode
from ..upstream import ROOT


def serialize_matrix(matrix):
    nodes = []
    seen = {}

    def intern(expr):
        if expr in seen:
            return seen[expr]
        if isinstance(expr, sp.Integer):
            node = Node("Integer", str(expr))
        elif isinstance(expr, sp.Rational):
            node = Node("Rational", str(expr))
        elif isinstance(expr, sp.Symbol):
            props = {"name": expr.name, "assumptions": {"real": expr.is_real}}
            node = Node("Symbol", json.dumps(props, sort_keys=True))
        elif expr.func in (sp.Add, sp.Mul, sp.Pow):
            node = Node(expr.func.__name__, "", tuple(intern(arg) for arg in expr.args))
        else:
            raise ValueError(f"Unexpected flight expression: {expr.func}")
        index = len(nodes)
        seen[expr] = index
        nodes.append(node)
        return index

    children = tuple(intern(expr) for expr in matrix)
    nodes.append(Node("Matrix", f"{matrix.rows},{matrix.cols}", children))
    return encode(nodes)


def evaluate(blob, values):
    stack = []
    for node in decode(blob):
        args = [stack[i] for i in node.children]
        if node.head in ("Integer", "Rational"):
            result = Fraction(node.payload)
        elif node.head == "Symbol":
            result = values[json.loads(node.payload)["name"]]
        elif node.head == "Add":
            result = sum(args)
        elif node.head == "Mul":
            result = Fraction(1)
            for arg in args:
                result *= arg
        elif node.head == "Pow" and len(args) == 2 and args[1].denominator == 1:
            result = args[0] ** int(args[1])
        elif node.head == "Matrix":
            rows, cols = map(int, node.payload.split(","))
            if rows * cols != len(args):
                raise ValueError("Wrong flight matrix shape")
            result = rows, cols, tuple(args)
        else:
            raise ValueError("Unsupported flight node")
        stack.append(result)
    return stack[-1]


def control_batch(destination):
    driver = runpy.run_path(str(ROOT / "materials/R3/dossiers/aerojac_inputs.py"))
    entries = 0

    def records():
        nonlocal entries
        for flight, name in enumerate(driver["archive_names"](), 1):
            matrix = driver["jacobian"](sp, flight)
            blob = serialize_matrix(matrix)
            point = {symbol: sp.Rational(int(symbol.name[1:]) - flight, 7)
                     for symbol in matrix.free_symbols}
            values = {symbol.name: Fraction(value) for symbol, value in point.items()}
            yield name, blob
            rows, cols, actual = evaluate(blob, values)
            expected = matrix.xreplace(point)
            if (rows, cols) != expected.shape or actual != tuple(map(Fraction, expected)):
                raise RuntimeError(f"Control replay mismatch: {name}")
            entries += len(actual)

    digest = seal(destination, records())
    verify(destination, digest)
    return {"archives": 20, "matrix_entries": entries, "sha256": digest}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    print(json.dumps(control_batch(parser.parse_args().destination), sort_keys=True))
