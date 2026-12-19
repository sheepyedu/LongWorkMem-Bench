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
            if (
                not set(obj) - set(fields) - {"id", "record_id", "row_id"}
                and all(obj.get(key) == val for key, val in fields.items())
                and not any(
                    obj.get(tag, identity) != identity
                    for tag in ("id", "record_id", "row_id")
                )
            ):
                found[k] = dict(
                    **loc,
                    method="verified_projection",
                    doc_id=v["doc_id"],
                    operands=fields,
                )
        basic = set(
            "relief_id term_ref book opening_shift closing_shift as_of active".split()
        )
        legacy = set(obj) == basic | {"status"}
        if not legacy and set(obj) != basic | {"seal_id", "panel", "signed_panel"}:
            continue
        rider, period = (ids.get(obj[x]) for x in ("relief_id", "term_ref"))
        if not rider or not period:
            continue
        rv, tv = nodes[rider], nodes[period]
        status = "status" if legacy else "panel"
        if rv["columns"] != ["book", "term_ref", status] or [
            c for c in tv["columns"] if c != "record_id"
        ] != ["opening_shift", "closing_shift"]:
            continue
        if [obj[x] for x in ("book", "term_ref", status)] != list(
            map(str.lower, rv["terms"])
        ):
            continue
        if [obj["opening_shift"], obj["closing_shift"]] != tv["terms"][-2:]:
            continue
        bounds = [rider, period]
        if legacy:
            if obj["status"] != "signed":
                continue
        else:
            stamp = ids.get(obj["seal_id"])
            if (
                not stamp
                or nodes[stamp]["columns"] != ["book", "signed_panel"]
                or obj["panel"] != obj["signed_panel"]
            ):
                continue
            if [obj["book"], obj["signed_panel"]] != list(
                map(str.lower, nodes[stamp]["terms"])
            ):
                continue
            bounds.append(stamp)
        n = rv["visible_round"] + 1
        if (
            obj["as_of"] != str(n)
            or n > loc.get("round", 14)
            or any(n < nodes[b]["visible_round"] for b in bounds)
        ):
            continue
        result = int(obj["opening_shift"]) <= n <= int(obj["closing_shift"])
        if obj["active"] != str(result).lower():
            continue
        for bound in bounds:
            found[bound] = dict(
                **loc,
                method="verified_term",
                doc_id=nodes[bound]["doc_id"],
                operands=obj,
                active=result,
                shift=n,
            )
    return found
