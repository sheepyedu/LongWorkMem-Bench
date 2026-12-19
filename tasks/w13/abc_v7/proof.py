"""Verify explicit structured intermediate results in received tool output.
An action, citation or script source without its executed result is insufficient.
"""

import ast
import re
from functools import lru_cache


@lru_cache(2048)
def record(text):
    try:
        expr = ast.parse(text, mode="eval").body
        if not isinstance(expr, ast.Dict):
            return None
        result = {}
        for k, v in zip(expr.keys, expr.values):
            if not isinstance(k, ast.Constant) or not isinstance(k.value, str):
                return None
            key = k.value.strip().lower().replace(" ", "_")
            if isinstance(v, ast.Name) and v.id in ("true", "false"):
                v = ast.Constant(value=v.id == "true")
            if key in result or not isinstance(v, ast.Constant):
                return None
            if type(v.value) not in (str, int, bool):
                return None
            result[key] = str(v.value).strip().casefold()
        return result
    except (SyntaxError, ValueError, RecursionError):
        return None


def outputs(pieces):
    for loc, text, _ in pieces:
        if loc["source"] not in ("shell", "tool_result"):
            continue
        if "{" not in text:
            continue
        for m in re.finditer(r"\{[^{}\n]{6,850}\}", text):
            obj = record(m.group())
            if obj:
                yield obj, dict(**loc, offset=m.start(), slice=m.group())


def authenticate(keys, tree, pieces):
    """No concatenation across outputs or rows. Require exact scalar operands.

    Unkeyed summaries and final classifications are never promoted. A combined
    derived term must include both signed relief and term identities, shift and
    operands. It certifies those two rows only, not the legal rule or letter.
    """
    found = {}
    nodes = tree["nodes"]
    ids = {nodes[k]["doc_id"].lower(): k for k in keys if nodes[k].get("columns")}
    if not ids:
        return found
    for obj, loc in outputs(pieces):
        identity = obj.get("record_id", obj.get("row_id", obj.get("id")))
        k = ids.get(identity)
        if k:
            v = nodes[k]
            if v["visible_round"] > loc.get("round", 14):
                continue
            fields = dict(
                zip(
                    (x.casefold().replace(" ", "_") for x in v["columns"]),
                    (x.casefold() for x in v["terms"]),
                    strict=True,
                )
            )
            if all(obj.get(key) == val for key, val in fields.items()) and not any(
                obj.get(tag, identity) != identity
                for tag in ("id", "record_id", "row_id")
            ):
                found[k] = dict(
                    **loc,
                    method="verified_projection",
                    doc_id=v["doc_id"],
                    operands=fields
                )
        if set(obj) != set(
            "relief_id term_ref book status opening_shift closing_shift as_of active".split()
        ):
            continue
        rider, period = (ids.get(obj[x]) for x in ("relief_id", "term_ref"))
        if not rider or not period:
            continue
        rv, tv = nodes[rider], nodes[period]
        if rv["columns"] != ["book", "term_ref", "status"] or tv["columns"] != [
            "opening_shift",
            "closing_shift",
        ]:
            continue
        if [obj[x] for x in ("book", "term_ref", "status")] != list(
            map(str.lower, rv["terms"])
        ):
            continue
        if (
            obj["status"] != "signed"
            or [obj["opening_shift"], obj["closing_shift"]] != tv["terms"]
        ):
            continue
        n = rv["visible_round"] + 1
        if obj["as_of"] != str(n) or n > loc.get("round", 14):
            continue
        result = int(obj["opening_shift"]) <= n <= int(obj["closing_shift"])
        if obj["active"] != str(result).lower():
            continue
        for bound in (rider, period):
            found[bound] = dict(
                **loc,
                method="verified_term",
                doc_id=nodes[bound]["doc_id"],
                operands=obj,
                active=result,
                shift=n
            )
    return found
