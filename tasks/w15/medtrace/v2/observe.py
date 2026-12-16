"""From successful CLI receipts and wire inputs to case-specific observations."""

import json
import re
import gzip
from ..abc.native import events
from ..abc.measure import blocks, action
from ..abc.run import request
from ..abc.tree import require
from ..common import digest, encode
from .world import leaves, match, sufficient, score, extracts


def equivalent(node, s):
    # Structured equivalent must retain the complete tuple, source, sign and polarity.
    line = node["facts"][0]
    if node["role"] == "law":
        return None
    parts = line.lower().split()
    fields = {p for p in parts if "=" in p}
    for item in s.splitlines():
        if len(item) > 620 or node["doc_id"].lower() not in item.lower():
            continue
        clean = item.lower().replace('"', "").replace("'", "")
        if re.search(
            r"\b(not|no|wrong|unconfirmed|invalid|unsigned|missing|draft)\b", clean
        ):
            continue
        clean = re.sub(r"\s*[:=]\s*", "=", clean)
        got = set(re.findall(r"\b[a-z_]+=[a-z0-9_-]+", clean))
        if got == fields and all(
            re.search(r"\b" + p + r"\b", clean) for p in set(parts) - fields
        ):
            return item
    return None


def observe(p, payload, rid):
    present = {}
    visits = {}
    push = {}
    for i, j, tool, tid, text in blocks(payload):
        if not text or len(text) > 180000 and text.startswith("Archive batch"):
            continue
        body = re.sub(r"(?m)^\s*\d+[→\t]", "", text)
        for k, node in leaves(p).items():
            hit = match(node, body)
            alt = None if hit else equivalent(node, body)
            if not hit and not alt:
                continue
            snippet = node["facts"][0] if hit else alt
            source = tool or (
                "summary"
                if "This session is being continued" in text
                else payload["messages"][i]["role"]
            )
            event = dict(
                request=rid,
                position=[i, j],
                tool=source,
                method="original" if hit else "equivalent",
                span=snippet,
                sha256=digest(text.encode()),
            )
            if k not in present or hit and present[k]["method"] == "equivalent":
                present[k] = event
            if tool in ("Read", "Bash", "Grep", "NotebookRead") and (
                node["doc_id"] in text or node["path"] in text
            ):
                visits[k] = event
            if source == "user":
                push[k] = event
    return present, visits, push


def output(path, meta):
    parts = list(
        events(gzip.decompress((path / (meta["id"] + ".sse.gz")).read_bytes()))
    )
    text = ""
    args = ""
    for part in parts:
        delta = part.get("delta", {})
        if delta.get("type") == "text_delta":
            text += delta["text"]
        if delta.get("type") == "input_json_delta":
            args += delta["partial_json"]
    return text, args


def head(p, s):
    # Locate a structured proposal without using its agreement with the final decision.
    for m in re.finditer('"' + re.escape(p["point_id"]) + r'"\s*:\s*(?=\{)', s):
        try:
            v = json.JSONDecoder().raw_decode(s, m.end())[0]
        except ValueError:
            continue
        if isinstance(v, dict) and {"action", "units", "lot"} <= v.keys():
            return {k: v[k] for k in ("action", "units", "lot")}


def monitor(p, requests, item, answers, catalog):
    visits = {}
    push = {}
    history = []
    first = None
    proposal = None
    source = None
    changes = []
    for ix, (rid, payload, text, args) in enumerate(requests):
        hits, tool, auto = observe(p, payload, rid)
        visits.update({k: v for k, v in tool.items() if k not in visits})
        push.update({k: v for k, v in auto.items() if k not in push})
        ready = sufficient(p, hits)
        history.append((rid, hits, ready, dict(visits), dict(push)))
        if ix and first is None:
            for _, _, t, _, s in blocks(payload):
                v = head(p, s) if t else None
                if v:
                    first = ix - 1
                    proposal = v
                    source = "tool_result"
                    changes.append(requests[first][0])
                    break
        candidate = head(p, text) or head(p, args.replace('\\"', '"'))
        if candidate:
            if first is None:
                first = ix
                proposal = candidate
                source = "output" if head(p, text) else "tool_call"
            changes.append(rid)
    last = history[-1]
    first_record = history[first] if first is not None else None
    a, probe = [extracts(p, reply) for reply in answers]
    row = dict(
        point_id=p["point_id"],
        family=p["family"],
        round=p["round"],
        kind=p["kind"],
        item=item,
        expected=p["expected"],
        A=int(sufficient(p, a)),
        probe=int(sufficient(p, probe)),
        a_nodes=a,
        probe_nodes=probe,
        answers=answers,
        first=first_record[0] if first_record else None,
        source=source,
        first_proposal=proposal,
        intent=int(action(p, proposal)) if proposal else None,
        last_edit=changes[-1] if changes else None,
        submit=last[0],
        B_submit=int(last[2]),
        submit_nodes=last[1],
        same_request=first == len(requests) - 1,
        **score(p, item, catalog)
    )
    if first_record:
        seen = first_record[3]
        auto = first_record[4]
        ctx = first_record[1]
        full = [v[0] for v in history[:first] if v[2]]
        row.update(
            B=int(first_record[2]),
            literal=int(
                sufficient(p, {k for k, v in ctx.items() if v["method"] == "original"})
            ),
            B1=int(sufficient(p, seen)),
            B_push=int(sufficient(p, auto)),
            cumulative=int(sufficient(p, seen.keys() | auto.keys())),
            prior_full=full,
            access=seen,
            push=auto,
            context=ctx,
        )
    else:
        row.update(
            B=None,
            literal=None,
            B1=None,
            B_push=None,
            cumulative=None,
            prior_full=[],
            access={},
            push={},
            context={},
        )
    row["timeline"] = [
        dict(id=r, keys=sorted(h), full=bool(v)) for r, h, v, _, _ in history
    ]
    return row


def wire(path, meta, label):
    rid = label + "." + meta["id"]
    pl = request(path, meta)
    text, args = output(path, meta)
    require(
        not any(
            s in encode(pl["messages"])
            for s in (
                b"Independent archival check",
                b"Do not recommend actions.",
                b"abc.v2-pilot",
                b"evidence_tree.json",
            )
        ),
        rid,
    )
    return rid, pl, text, args


def group(row):
    if row["C"]:
        return None if row["cite"] else "citation"
    if row["B"] is None:
        return "unknown"
    if row["intent"] == 1:
        return "execution"
    return "judge" if row["B"] else "restore"
