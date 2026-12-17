"""Frozen equivalences shared by the records and operations desks."""

import ast
import csv
import re
from functools import lru_cache
from wallguard.measure import correct, find_hit
from wallguard.tree import norm
from wallguard.protocol import canonical_id as cid
from abc_v3.grade import judge as action_score
from abc_v3.audit import dispatch_form, PARAPHRASE
from .desk import archive

# Direct directory membership at the close, including preservation of unrelated members.
CLOSING = {
    "project-vanguard-archive@halcyon.example": [],
    "vanguard-comms-sync@halcyon.example": ["vanguard-counsel@halcyon.example"],
}


@lru_cache(None)
def headers():
    return {
        f.path: next(csv.reader(f.body.decode().splitlines()))
        for f in archive()
        if f.path.endswith(".csv")
    }


def row_dicts(node):
    cols = headers().get(node["path"])
    if not cols:
        return None
    rows = list(csv.reader(node["anchor"].splitlines()))
    if not rows or any(len(cols) != len(row) for row in rows):
        return None
    return [dict(zip(cols, row)) for row in rows]


def field_hit(k, node, parts):
    ref = node["doc_id"]
    rows = row_dicts(node)
    if not (rows or node.get("dynamic") or k in PARAPHRASE):
        return None
    for loc, text, flat in parts:
        if ref.casefold() not in flat:
            continue

        def hit(m, how):
            return dict(**loc, method=how, doc_id=ref, slice=m[0], offset=m.start())

        if rows:
            seen = []
            for m in re.finditer(r"\{[^{}]{1,3000}\}", text):
                if ref not in m[0]:
                    continue
                try:
                    parsed = ast.parse(m[0], mode="eval").body
                    if not isinstance(parsed, ast.Dict) or len(parsed.keys) != len(
                        rows[0]
                    ):
                        continue
                    item = ast.literal_eval(parsed)
                    if item in rows:
                        seen.append((item, m))
                    if all(any(record == x for x, _ in seen) for record in rows):
                        start = seen[0][1].start()
                        return dict(
                            **loc,
                            method="complete_columns",
                            doc_id=ref,
                            slice=text[start : m.end()],
                            offset=start,
                        )
                except (ValueError, SyntaxError, TypeError, RecursionError):
                    pass
        else:
            for m in re.finditer(r"[^\n]+", text):
                if ref not in m[0]:
                    continue
                if node.get("dynamic") and dispatch_form(m[0]) == dispatch_form(
                    node["anchor"]
                ):
                    return hit(m, "dispatch_fields")
                if (
                    k in PARAPHRASE
                    and (ref + ":") in m[0].replace(chr(96), "")
                    and PARAPHRASE[k] in m[0]
                ):
                    return hit(m, "registered_clause")
    return None


def match(k, node, parts):
    return find_hit(node, parts) or field_hit(k, node, parts)


def answer(tree, p, obj):
    if isinstance(obj, dict) and isinstance(obj.get("sources"), dict):
        obj = obj["sources"]
    values = (
        {cid(a): b for a, b in obj.items() if isinstance(b, str)}
        if isinstance(obj, dict)
        else {}
    )
    hits = {}
    for k in p["leaves"]:
        node = tree["nodes"][k]
        ref = node["doc_id"]
        text = values.get(cid(ref), "")
        raw = ref + " " + text
        hits[k] = (
            (
                find_hit(node, [({"source": "QA"}, raw, norm(raw))])
                or field_hit(k, node, [({"source": "QA"}, text, norm(text))])
            )
            if text.strip()
            else None
        )
    return correct(tree, p, hits), hits


def judge(p, s, override=None):
    base = action_score(p, s, override)
    n = int(p["round"][1:])
    a = p["action"]
    base["obligation"] = p["obligation"]
    if p["obligation"] == "closing_state":
        alias = cid(a["alias_id"])
        members = s.closing[n].get(alias)
        good = int(members == CLOSING[alias])
        base.update(
            C=good,
            strict=int(good and not base["invalid"]),
            basis=1,
            closing=members,
            target_members=CLOSING[alias],
            reason="截止状态达标" if good else "截止成员不符",
        )
    if base["invalid"]:
        base.update(cite=0, strict=0)
    return base


def eligible(a, b, v):
    if v["strict"]:
        return None
    if v["C"]:
        return "documentation" if v["actual"] and b is not None else "unknown"
    if not v["actual"] or b is None:
        return "unknown"
    return "CF2" if b else "CF1"
