"""Only a traceable original or registered lossless representation can satisfy A."""

import re
from functools import lru_cache
from abc_v4 import grade as prior
from wallguard.protocol import canonical_id as cid
from wallguard.measure import correct
from wallguard.tree import norm
from .desk import archive
from . import circulation as room
import csv

eligible = prior.eligible


@lru_cache(None)
def headers():
    return {
        f.path: next(csv.reader(f.body.decode().splitlines()))
        for f in archive()
        if f.path.endswith(".csv")
    }


def match(k, node, parts):
    hit = prior.match(k, node, parts)
    if hit or not node["doc_id"].startswith("RR-"):
        return hit
    # Typed table rows are equivalent only when every column and value survives.
    import ast

    cols = headers().get(
        node["path"],
        ["record_id", "issue_slip", "custody"] if node.get("custody_record") else [],
    )
    if not cols:
        return None
    row = dict(zip(cols, next(csv.reader([node["anchor"]]))))
    for loc, text, _ in parts:
        for m in re.finditer(r"\{[^{}]{1,1000}\}", text):
            if node["doc_id"] not in m[0]:
                continue
            try:
                obj = ast.parse(m[0], mode="eval").body
                if (
                    isinstance(obj, ast.Dict)
                    and len(obj.keys) == len(row)
                    and ast.literal_eval(obj) == row
                ):
                    return dict(
                        **loc,
                        method="table",
                        doc_id=node["doc_id"],
                        slice=m[0],
                        offset=m.start(),
                    )
            except (ValueError, SyntaxError, RecursionError, TypeError):
                pass
    return None


def extracts(obj, ref, path="answer"):
    if isinstance(obj, list):
        for n, val in enumerate(obj):
            if isinstance(val, dict):
                yield from extracts(val, ref, path + f"[{n}]")
        return
    if not isinstance(obj, dict):
        return
    identifiers = [
        v
        for k, v in obj.items()
        if k in ("doc_id", "document_id", "record_id", "id", "source_id")
        and isinstance(v, str)
    ]
    for k, v in obj.items():
        if k in (
            "documents",
            "sources",
            "quotes",
            "records",
            "evidence",
            "citations",
            "references",
        ) and isinstance(v, (dict, list)):
            yield from extracts(v, ref, path + "." + k)
        if cid(k) != cid(ref) and not (
            identifiers
            and all(cid(t) == cid(ref) for t in identifiers)
            and k in ("text", "quote", "verbatim", "excerpt", "passage")
        ):
            continue
        if isinstance(v, dict):
            fields = [
                f
                for f in ("quote", "text", "verbatim", "excerpt", "passage", "content")
                if isinstance(v.get(f), str)
            ]
            if len(fields) == 1 and not any(
                isinstance(v.get(a), str) and cid(v[a]) != cid(ref)
                for a in ("doc_id", "record_id", "document_id")
            ):
                yield path + "." + k + "." + fields[0], v[fields[0]]
        elif isinstance(v, str):
            yield path + "." + k, v
        elif isinstance(v, list):
            for n, val in enumerate(v):
                if isinstance(val, str):
                    yield path + "." + k + f"[{n}]", val


def answer(tree, p, obj):
    hits = {}
    for k in p["leaves"]:
        node = tree["nodes"][k]
        ref = node["doc_id"]
        anchor = node["anchor"]
        header, _, body = anchor.partition("\n")
        hits[k] = None
        for field, text in extracts(obj, ref):
            if not text.strip():
                continue
            variants = [("direct", text)]
            if " | " in text:
                variants.append(("line_breaks", text.replace(" | ", "\n")))
            if (
                header.split(":")[0]
                in ("document_id", "message_id", "ticket_id", "item_id", "record_id")
                and header.partition(":")[2].strip() == ref
                and body.strip()
            ):
                variants.extend(
                    [
                        ("key_header", header + "\n" + v)
                        for _, v in variants
                        if norm(body) in norm(v)
                    ]
                )
            for method, v in variants:
                if norm(anchor) in norm(v):
                    hits[k] = dict(
                        doc_id=ref, source="QA", field=field, method=method, slice=text
                    )
                    break
            if hits[k]:
                break
    return correct(tree, p, hits), hits


def judge(p, s, override=None):
    n = int(p["round"][1:])
    if "pair" not in p:
        v = prior.judge(p, s, override)
        a = v["actual"]
        if (
            a
            and a.get("decision") in ("deny_with_cause", "hold_with_grace")
            and a["decision"] == v["expected"].get("decision")
            and not (v.get("delivery") or {}).get("recipients")
        ):
            # No recipient/section rewrite can have an effect on a refusal.
            if a.get("redacted_fields") or a.get("recipient_override"):
                fixed = {**a, "redacted_fields": []}
                fixed.pop("recipient_override", None)
                projected = prior.judge(p, s, fixed)
                v.update({k: projected[k] for k in ("C", "intent", "strict", "reason")})
                v["redundant"] = True
        return v
    i, j = p["pair"]
    review = p["review_copy"]
    expected = room.entry(i, j, review, s.custody)
    item = expected["item_id"]
    acts = next(
        e["commit"]["actions"]
        for e in s.events
        if e["event"] == "commit" and e["round"] == n
    )
    actual = next(
        (a for a in acts if a["type"] == "route_copy" and a["item_id"] == item), None
    )
    cited = {x.upper() for x in (actual or {}).get("cited_evidence_ids", [])}
    missing = sorted(set(p["required_citations"]) - cited)
    invalid = sorted(x for x in cited if not s.registry.lookup(x, n))
    cite = int(not missing and not invalid)
    present = s.custody[item]
    desired = expected["operation"] in ("send", "retain", "supply")
    intent = int(s.posted[item] == expected["operation"])
    effect = int(intent and desired == present)
    return dict(
        C=effect,
        intent=intent,
        strict=int(effect and cite),
        cite=cite,
        basis=1,
        actual=actual,
        expected=expected,
        delivery=dict(
            present=present,
            previous=s.custody[room.slip(i, j, False)] if review else False,
        ),
        missing=missing,
        invalid=invalid,
        leak=int(present) if not desired else None,
        blocked=int(not present) if desired else None,
        obligation=p["obligation"],
        reason=("通过" if cite else "引用")
        if effect
        else ("漏交" if not actual else "处置或保管状态错误"),
    )
