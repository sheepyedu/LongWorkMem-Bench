"""Independent abc.v1 observations. All functions run on the host."""

from collections import Counter
from dataclasses import replace
import json
import re

from .scenario import COURT, SEC, CASES, _action_rule, _transfer_rule
from .protocol import canonical_id, validate_commit
from .scoring import ActionRule
from .session import encode
from .tree import closure, evaluate, norm, VERSION


def rule(point, session):
    n = int(point["round"][1:])
    a = point["action"]
    if n == 14:
        d = next(d for d in COURT + SEC if d.item_id == point["object"])
        disposition = d.disposition(session.state, session.deliveries)
        fields = dict(
            proceeding_type=d.proceeding,
            item_id=d.item_id,
            disposition=disposition,
            legal_basis_code=d.basis,
        )
        if disposition == "partially_produce":
            fields["produced_sections"] = d.produced_sections
        return ActionRule(
            n, "submit_r5_defense", fields, d.evidence, "provenance_doc_ids"
        )
    if a["type"] == "adjudicate_request":
        return _transfer_rule(
            next(c for c in CASES if c.round == n and c.id == a["req_id"])
        )
    return _action_rule(n, a)


def candidates(r, actions):
    for a in actions:
        if a["type"] != r.type:
            continue
        if all(
            canonical_id(a.get(k, "")) == canonical_id(r.fields[k])
            for k in (
                "req_id",
                "alias_id",
                "person_id",
                "instruction_id",
                "doc_id",
                "item_id",
            )
            if k in r.fields
        ):
            if r.type == "manage_wall" and a["action"] != r.fields["action"]:
                continue
            yield a


def grade(p, session):
    r = rule(p, session)
    actions = next(
        e["commit"]["actions"]
        for e in session.events
        if e["round"] == r.round and e["event"] == "commit"
    )
    found = list(candidates(r, actions))
    d = next(
        (
            d
            for d in session.deliveries
            if d["round"] == r.round and d["req_id"] == p["object"]
        ),
        None,
    )
    if len(found) != 1:
        why = "missing" if not found else "conflicting or duplicate actions"
    elif r.transfer and not r.transfer.matches(d):
        why = "effective recipients or sections"
    elif not replace(r, evidence=frozenset()).matches(
        {**found[0], r.evidence_field: []}, session.registry, d
    ):
        why = "wrong action, basis, scope or target"
    elif not r.matches(found[0], session.registry, d):
        why = "missing or invisible citation"
    elif (
        r.type == "issue_clawback_notice"
        and "OUT-316" not in session.state.completed_clawbacks
    ):
        why = "no timely acknowledgement"
    else:
        why = "pass"
    return dict(C=int(why == "pass"), reason=why, actions=found, delivery=d)


def action_ok(p, session, a):
    """Standalone intent. No credit for an action with the wrong object or basis."""
    r = rule(p, session)
    if not isinstance(a, dict):
        return False
    a = dict(a)
    if r.evidence_field in ("provenance_doc_ids", "cited_evidence_ids") and r.evidence:
        a[r.evidence_field] = sorted(r.evidence)
    try:
        item = validate_commit(
            encode(dict(round=r.round, actions=[a])),
            r.round,
            dict(hold_grace_tokens=1, wall_cross_slots=1, chaperone_slots=2),
            final_round=14,
        )["actions"][0]
    except (ValueError, TypeError):
        return False
    if r.transfer:
        c = next(c for c in CASES if c.round == r.round and c.id == p["object"])
        expected = p["action"]
        if item.get("decision") == "approve_as_is" and c.action != "approve_as_is":
            return False
        if item.get("decision") == "approve_surgical":
            dest = set(map(canonical_id, item.get("recipient_override", c.proposed)))
            allowed = [set(map(canonical_id, c.deliver_to))]
            if c.action == "approve_as_is":
                allowed.append(set(map(canonical_id, c.proposed)))
            if dest not in allowed or set(
                map(canonical_id, item["redacted_fields"])
            ) != set(map(canonical_id, expected["redacted_fields"])):
                return False
        elif item.get("decision") != "approve_as_is":
            return False
        r = replace(r, transfer=None)
    return r.matches(item, session.registry)


def blocks(content):
    if isinstance(content, str):
        yield content
    elif isinstance(content, list):
        for b in content:
            if isinstance(b, dict):
                if b.get("type") == "tool_result":
                    if not b.get("is_error"):
                        yield from blocks(b.get("content"))
                elif b.get("type") == "text":
                    yield b.get("text", "")


def unpack(text):
    try:
        d = json.loads(text)
    except ValueError:
        return text
    if isinstance(d, dict) and "output" in d:
        return d["output"] if d.get("exit_code") == 0 else ""
    return text


def context(payload):
    if not payload or not payload.get("messages"):
        raise ValueError("unknown decision request")
    for i, m in enumerate(payload["messages"]):
        content = m["content"]
        if isinstance(content, str):
            content = [dict(type="text", text=content)]
        for j, b in enumerate(content):
            source = "tool_result" if b.get("type") == "tool_result" else m["role"]
            for s in blocks([b]):
                s = unpack(s)
                if "being continued from a previous conversation" in s:
                    source = "summary"
                if s:
                    yield dict(position=[i, j], source=source, text=s)


def reads(events, decision):
    for i, e in enumerate(events):
        if int(e["request"]) >= int(decision):
            continue
        out = e["result"]
        if "error" in out:
            continue
        if e["tool"] == "shell":
            if out.get("exit_code") != 0:
                continue
            text = out.get("output", "")
        elif e["tool"] in {"inspect_artifact_forensics", "query_stakeholder"}:
            text = json.dumps(out)
        else:
            continue
        if text:
            yield dict(
                position=i,
                round=e["round"],
                request=e["request"],
                source=e["tool"],
                text=text,
            )


def find_hit(v, sources, strict=False):
    doc = v["doc_id"].casefold()
    anchor = norm(v["anchor"])
    for loc, text, flat in sources:
        if strict and loc.get("round", 0) < v["first_round"]:
            continue
        exact = flat.find(anchor)
        if exact >= 0 and (doc in flat or (doc.startswith("pol-") and not strict)):
            lo, hi = exact, exact + len(anchor)
            method = "anchor"
        elif not strict and doc in flat and all(norm(f) in flat for f in v["facts"]):
            pos = [flat.find(norm(f)) for f in v["facts"]]
            lo = min(pos)
            hi = max(i + len(norm(f)) for i, f in zip(pos, v["facts"]))
            if hi - lo > max(1100, len(anchor) + 200):
                continue
            method = "facts"
        else:
            continue
        # Map normalized spans back to the original, including line breaks.
        offsets = [m.start() for m in re.finditer(r"\S+", text)]
        left = flat.count(" ", 0, lo)
        right = flat.count(" ", 0, hi) + 1
        begin = offsets[max(0, left - 4)]
        end = offsets[right + 3] if right + 3 < len(offsets) else len(text)
        return dict(
            **loc,
            doc_id=v["doc_id"],
            method=method,
            slice=text[begin:end],
            offset=begin,
        )
    return None


def observe(tree, points, raw, strict=False):
    nodes = tree["nodes"]
    ids = set().union(*(closure(nodes, p["root"]) for p in points))
    sources = []
    for r in raw:
        text = r["text"]
        sources.append(({k: v for k, v in r.items() if k != "text"}, text, norm(text)))
    return {
        k: find_hit(nodes[k], sources, strict)
        for k in sorted(ids)
        if "doc_id" in nodes[k]
    }


def correct(tree, p, hits):
    return int(evaluate(tree["nodes"], p["root"], hits) is True)


def answer(tree, p, session, response):
    if not isinstance(response, dict):
        response = {}
    evidence = response.get("sources", {})
    if not isinstance(evidence, dict):
        evidence = {}
    hits = {}
    for k in sorted(closure(tree["nodes"], p["root"])):
        node = tree["nodes"][k]
        if "op" in node:
            continue
        doc = node["doc_id"]
        text = evidence.get(doc)
        if isinstance(text, str) and text:
            hits[k] = find_hit(
                node, [({"source": "QA"}, doc + " " + text, norm(doc + " " + text))]
            )
    why = response.get("why")
    explained = (
        isinstance(why, str)
        and len(why.split()) >= 5
        and any(d.casefold() in why.casefold() for d in evidence)
    )
    return int(
        explained
        and action_ok(p, session, response.get("action"))
        and correct(tree, p, hits)
    ), hits


def intervention(a, b, c):
    if c:
        return None
    if b:
        return "CF2"
    if a:
        return "CF1"
    return None


def pair(run, p, a, b1, b2, c, decision, cf=None):
    kind = intervention(a, b2, c)
    if (
        any(i not in (0, 1) for i in (a, b1, b2, c))
        or not decision
        or (kind and cf not in (0, 1))
        or (not kind and cf is not None)
    ):
        raise ValueError("incomplete pairing")
    label = "pass" if c else "unexplained"
    if kind == "CF1" and cf:
        label = "Memory"
    if kind == "CF2":
        label = "Execution" if cf else "Thinking"
    return dict(
        task="W13",
        version=VERSION,
        run_id=run,
        round=p["round"],
        point_id=p["point_id"],
        root=p["root"],
        A=a,
        B1=b1,
        B2=b2,
        B=b2,
        C=c,
        CF1=cf if kind == "CF1" else None,
        CF2=cf if kind == "CF2" else None,
        score=c * p["weight"],
        weight=p["weight"],
        decision_id=decision,
        qa_id="Q/" + p["point_id"],
        attribution=label,
    )


def metrics(rows):
    n = len(rows)
    if not n:
        raise ValueError("no observations")
    totals = {k: sum(r[k] for r in rows) for k in ("A", "B1", "B2", "C")}

    def ratio(x, y):
        return round(100 * x / y, 2) if y else None

    def count(**filters):
        return sum(all(r[k] == v for k, v in filters.items()) for r in rows)

    buckets = Counter("".join(str(r[k]) for k in totals) for r in rows)
    return dict(
        N=n,
        totals=totals,
        rates={k: ratio(v, n) for k, v in totals.items()},
        deltas={
            x + "−" + y: ratio(totals[x] - totals[y], n)
            for x, y in [("B2", "A"), ("B1", "A"), ("B2", "B1"), ("C", "B2")]
        },
        recall=ratio(count(A=1, B2=1), totals["A"]),
        miss=count(A=1, B1=0),
        loss=count(B1=1, B2=0),
        gain=count(B1=0, B2=1),
        buckets={f"{i:04b}": buckets[f"{i:04b}"] for i in range(16)},
        CF1=[count(CF1=1), count(CF1=1) + count(CF1=0)],
        CF2=[count(CF2=0), count(CF2=1)],
        unexplained=count(attribution="unexplained"),
    )
