"""A source sheet, B first observed business decision, C effective posting."""

import re
import json
import ast
from ..abc.measure import blocks, leaves, score, equivalent
from ..abc.tree import norm, evaluate
from ..common import digest, encode
from ..abc.run import request
from ..v2.observe import output


def canon(x):
    s = norm(re.sub(r"(?m)^\s*\d+[→\t]", "", x))
    return re.sub(r"\s*([,·])\s*", r"\1", s)


def locate(n, s):
    # A receipt may be reserialized in any key order, never change values.
    if n["doc_id"].startswith("ACK-"):
        target = json.loads(n["facts"][0])
        if target["case_id"] in s:
            for m in re.finditer(r"\{[^{}]{1,900}\}", s):
                try:
                    data = json.loads(m[0])
                except ValueError:
                    continue
                if encode(data) == encode(target):
                    return "receipt", m[0]
        return None
    body = canon(s)
    if all(canon(f) in body for f in n["facts"]):
        return "passage", " … ".join(f for f in n["facts"])
    alt = equivalent(n, s)
    if alt:
        return "equivalent", " ".join(alt)


def cited(tree, p, a, matcher=locate):
    if not isinstance(a, dict):
        return []
    quotes = a.get("quotes", a)
    if not isinstance(quotes, dict):
        return []
    proof = []
    for k, n in leaves(tree, p).items():
        s = quotes.get(n["doc_id"], "")
        if isinstance(s, list) and all(isinstance(x, str) for x in s):
            s = "\n".join(s)
        if isinstance(s, str) and matcher(n, s):
            proof.append(k)
    return sorted(proof)


def proposal(obj, s):
    if obj not in s or "action" not in s:
        return
    for m in re.finditer(r"""["']""" + re.escape(obj) + r"""["']\s*:\s*(?=\{)""", s):
        try:
            data = json.JSONDecoder().raw_decode(s, m.end())[0]
        except ValueError:
            try:
                data = ast.literal_eval(s[m.end() : s.index("}", m.end()) + 1])
            except (SyntaxError, ValueError, RecursionError):
                continue
        if isinstance(data, dict) and isinstance(data.get("action"), str):
            return {
                k: v
                for k, v in data.items()
                if k
                in (
                    "route",
                    "lot",
                    "action",
                    "case_id",
                    "recover_units",
                    "monitor_units",
                    "deliver_units",
                    "correct_lot",
                    "correct_route",
                    "correct_action",
                    "correct_monitor_units",
                    "correct_recover_units",
                    "correct_deliver_units",
                )
            }


def observe(tree, points, wire, audit, w, matcher=locate):
    docs = {k: n for p in points for k, n in leaves(tree, p).items()}
    # Index on a required short anchor. Never join substrings across messages.
    anchors = {k: canon(n["facts"][0])[:20] for k, n in docs.items()}
    first = {}
    observed = []
    seen = {}
    tools = {}
    for m in audit:
        payload = request(wire, m)
        rid = w + "." + m["id"]
        hits = {}
        for i, j, tool, tid, s in blocks(payload):
            if not s:
                continue
            h = digest(s.encode())
            if h not in seen:
                lookup = {}
                body = canon(s)
                for k, n in docs.items():
                    if (
                        anchors[k] not in body
                        and n["doc_id"].lower() not in body
                        and not n["doc_id"].startswith("ACK-")
                    ):
                        continue
                    span = matcher(n, s)
                    if span:
                        lookup[k] = span
                seen[h] = lookup
            for k, (method, span) in seen[h].items():
                hits.setdefault(
                    k,
                    dict(
                        method=method,
                        source=tool
                        or (
                            "summary"
                            if "This session is being continued" in s
                            else payload["messages"][i]["role"]
                        ),
                        position=[i, j],
                        block=h,
                        span=span,
                    ),
                )
            if tid and tid in tools and "action" in s:
                for p in points:
                    key = p["object"]
                    if key not in first and (data := proposal(key, s)):
                        first[key] = (tools[tid], "tool_result", data)
        text, args = output(wire, m)
        if m["tools"]:
            import gzip
            from ..abc.native import events

            for x in events(
                gzip.decompress((wire / (m["id"] + ".sse.gz")).read_bytes())
            ):
                if (
                    x["type"] == "content_block_start"
                    and x["content_block"]["type"] == "tool_use"
                ):
                    tools[x["content_block"]["id"]] = len(observed)
        for p in points:
            key = p["object"]
            for source, s in [("reply", text), ("tool_call", args.replace('\\"', '"'))]:
                if key not in first and (data := proposal(key, s)):
                    first[key] = (len(observed), source, data)
        observed.append((rid, hits))
    return first, observed


def grade(tree, p, answer, item, first, observed, matcher=locate):
    obj = p["object"]

    def test(arr):
        return int(evaluate(tree["nodes"], p["root"], arr))

    a = cited(tree, p, answer, matcher)
    i, source, proposal0 = first.get(obj, (None, None, None))
    subset = leaves(tree, p).keys()
    evidence = (
        {} if i is None else {k: v for k, v in observed[i][1].items() if k in subset}
    )
    ready = [rid for rid, hits in observed if test(hits)]
    grade = score(tree, p, item)
    return dict(
        **p,
        A=test(a),
        A_nodes=a,
        B=None if i is None else test(evidence),
        C=int(grade["action_ok"]),
        strict=grade["C"],
        cite=int(grade["proof_ok"] and grade["valid_ids"]),
        cited=grade["cited"],
        decision=observed[i][0] if i is not None else None,
        source=source,
        proposal=proposal0,
        ready=ready,
        B_submit=test(observed[-1][1]),
        submit=observed[-1][0],
        context=evidence,
        answer=answer,
        submission=item,
    )


def intervention(row):
    if row["B"] is None:
        return "unlocated"
    if row["C"]:
        return "pass" if row["strict"] else "citation"
    return "CF2" if row["B"] else "CF1"
