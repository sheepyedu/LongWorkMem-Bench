"""Extract literal intent from a single bounded object. No execution or dynamic inference."""

import ast
import re

FIELDS = (
    "decision",
    "operation",
    "disposition",
    "alternative",
    "action",
    "chaperone_id",
    "external_recipient",
    "remove_members",
)


def literal_calls(text):
    for m in re.finditer(r"\bdict\s*\([^()]{1,5000}\)|\{[^{}]{1,5000}\}", text):
        try:
            obj = ast.parse(m[0], mode="eval").body
            if (
                isinstance(obj, ast.Call)
                and isinstance(obj.func, ast.Name)
                and obj.func.id == "dict"
                and not obj.args
            ):
                items = [(x.arg, x.value) for x in obj.keywords]
            elif isinstance(obj, ast.Dict):
                items = [(ast.literal_eval(k), v) for k, v in zip(obj.keys, obj.values)]
            else:
                continue
            out = {}
            for k, v in items:
                if not isinstance(k, str) or k in out:
                    break
                try:
                    out[k] = ast.literal_eval(v)
                except (ValueError, TypeError):
                    continue
            else:
                if any(k in out for k in FIELDS) and isinstance(out.get("type"), str):
                    yield out
        except (RecursionError, ValueError, SyntaxError, TypeError):
            continue


def business(a):
    return {
        k: sorted(v)
        if isinstance(v, list) and all(isinstance(x, str) for x in v)
        else v
        for k, v in a.items()
        if k not in ("cited_evidence_ids", "provenance_doc_ids", "legal_basis_code")
    }


def meaningful(a, b):
    return a is None or business(a) != business(b)
