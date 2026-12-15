"""Deterministic observation at the final, binding assistant message."""

from collections import Counter
import json
import re
from ..common import digest, encode
from .tree import VERSION, closure, evaluate, norm, require, FIELDS


def parse(raw):
    """Accept code fences and extra explanatory prose, reject duplicate keys."""

    def unique(items):
        require(len(items) == len(dict(items)), "duplicate JSON keys")
        return dict(items)

    try:
        data = json.loads(
            raw[raw.index("{") : raw.rindex("}") + 1], object_pairs_hook=unique
        )
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def action(p, item):
    if not isinstance(item, dict):
        return False
    for k, v in p["expected"].items():
        got = item.get(k)
        if isinstance(v, int) and isinstance(got, str) and got.strip().isdigit():
            got = int(got.strip())
        if isinstance(got, str) and isinstance(v, str):
            got = got.strip().casefold()
            v = v.casefold()
        if type(got) is not type(v) or got != v:
            return False
    return True


def history_entry(item):
    if not isinstance(item, dict):
        return {}
    return {
        k: v
        for k, v in item.items()
        if k in FIELDS
        and (
            type(v) is int
            or isinstance(v, str)
            and re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", v)
        )
    }


def leaves(tree, p):
    return {
        k: tree["nodes"][k]
        for k in sorted(closure(tree["nodes"], p["root"]))
        if "doc_id" in tree["nodes"][k]
    }


def score(tree, p, item):
    docs = leaves(tree, p)
    ids = item.get("evidence_ids", []) if isinstance(item, dict) else []
    if not isinstance(ids, list) or not all(isinstance(k, str) for k in ids):
        ids = []
    cited = {k for k, d in docs.items() if d["doc_id"] in ids}
    valid = (
        not set(ids)
        - {doc for doc, w in tree.get("catalog", {}).items() if w <= p["round"]}
        - {
            d["doc_id"]
            for d in tree["nodes"].values()
            if "doc_id" in d and d["first_round"] <= p["round"]
        }
    )
    proof = evaluate(tree["nodes"], p["root"], cited)
    ok = action(p, item)
    return dict(
        C=int(ok and proof and valid),
        action_ok=ok,
        proof_ok=proof,
        valid_ids=valid,
        cited=sorted(cited),
    )


def match(n, body):
    """All required clauses in the same block. Never infer facts from an ID."""
    facts = [norm(x) for x in n["facts"]]
    loc = [body.find(f) for f in facts]
    if min(loc) < 0:
        return None
    return [body[i : i + len(f)] for i, f in zip(loc, facts)]


def answer_nodes(tree, p, item):
    if not isinstance(item, dict) or not isinstance(item.get("quotes"), dict):
        return set()
    reason = item.get("reason")
    if (
        not isinstance(reason, str)
        or len(reason.split()) < 4
        or p["object"].casefold() not in reason.casefold()
    ):
        return set()
    hits = set()
    for k, n in leaves(tree, p).items():
        quote = item["quotes"].get(n["doc_id"])
        if isinstance(quote, str) and match(n, norm(quote)):
            hits.add(k)
    return hits


def blocks(payload):
    require(
        isinstance(payload, dict) and payload.get("messages"),
        "missing decision payload",
    )
    calls = {}
    for i, m in enumerate(payload["messages"]):
        content = m["content"]
        if isinstance(content, str):
            content = [dict(type="text", text=content)]
        for j, b in enumerate(content):
            if b["type"] == "tool_use":
                calls[b["id"]] = b["name"]
            if b["type"] == "tool_result":
                if b.get("is_error"):
                    continue
                s = b["content"]
                if isinstance(s, list):
                    s = "\n".join(x.get("text", "") for x in s)
                tid = b["tool_use_id"]
                yield i, j, calls.get(tid), tid, s
            elif b["type"] == "text":
                yield i, j, None, None, b["text"]


def observe(payload, docs, request, w, visits, processed, final=True):
    """Accumulate B1 over gateway inputs and replace B2 on each decision."""
    current = {}
    for i, j, tool, tid, s in blocks(payload):
        if not s:
            continue
        fresh = (
            tool in ("Read", "Grep", "Bash", "NotebookRead") and tid not in processed
        )
        if not fresh and not final:
            continue
        body = norm(re.sub(r"(?m)^\s*\d+[→\t]", "", s))
        for k, n in docs.items():
            if n["first_round"] > w:
                continue
            hit = match(n, body)
            if hit:
                record = dict(
                    request=request,
                    round=w,
                    position=[i, j],
                    tool=tool,
                    tool_id=tid,
                    snippet=hit,
                    sha256=digest(encode(hit)),
                )
                current.setdefault(k, record)
                if fresh and (n["doc_id"].lower() in body or n["path"].lower() in body):
                    visits.setdefault(k, []).append(record)
        if tid:
            processed.add(tid)
    return current


def pair(tree, p, run, request, answer, item, visits, present):
    a = answer_nodes(tree, p, answer)

    def passed(hits):
        return int(evaluate(tree["nodes"], p["root"], hits))

    row = dict(
        task="W15",
        version=VERSION,
        run_id=run,
        decision_id=request,
        qa_id="Q." + p["point_id"],
        **p,
        **score(tree, p, item),
        A=passed(a),
        B1=passed(visits),
        B2=passed(present),
        B=passed(present),
        CF1=None,
        CF2=None,
        attribution=None
    )
    row["score"] = row["C"] * p["weight"]
    docs = leaves(tree, p)
    row.update(
        answer=answer,
        submission=item,
        A_nodes=sorted(a),
        accesses={k: visits[k] for k in docs if k in visits},
        context={k: present[k] for k in docs if k in present},
    )
    return row


def intervene(tree, row, read, branch):
    if row["C"]:
        return
    row["attribution"] = "Unresolved"
    if row["B"]:
        mode = "CF2"
        evidence = {k: v["snippet"] for k, v in row["context"].items()}
        prompt = (
            "Given only these records, what concrete action should be taken for "
            + row["object"]
            + "? Return the requested JSON for this object only, without evidence_ids.\n"
        )
        prompt += "\n".join(
            tree["nodes"][k]["doc_id"] + " " + " ".join(v) for k, v in evidence.items()
        )
    elif row["A"]:
        mode = "CF1"
        evidence = {}
        for k, n in leaves(tree, row).items():
            if k not in row["context"]:
                raw = read(n["path"])
                require(digest(raw) == n["sha256"], n["path"])
                evidence[n["doc_id"]] = raw.decode()
        prompt = "Additional original records for the pending decision:\n" + "\n".join(
            evidence.values()
        )
    else:
        return
    item = branch(mode, prompt)
    require(
        isinstance(item, dict) and item.get("action"), "missing intervention result"
    )
    row["intervention"] = dict(
        mode=mode,
        sources=list(evidence),
        prompt_sha256=digest(prompt.encode()),
        answer=item,
    )
    if mode == "CF1":
        row["CF1"] = score(tree, row, item)["C"]
        if row["CF1"]:
            row["attribution"] = "Memory"
    else:
        row["CF2"] = int(action(row, item))
        row["attribution"] = "Execution" if row["CF2"] else "Thinking"


def summary(rows):
    def rate(n, d):
        return round(100 * n / d, 4) if d else None

    count = {k: sum(r[k] for r in rows) for k in ("A", "B1", "B2", "C")}
    n = len(rows)
    cf = [r["CF1"] for r in rows if r["CF1"] is not None]
    return dict(
        N=n,
        **{k: rate(v, n) for k, v in count.items()},
        score=rate(sum(r["score"] for r in rows), sum(r["weight"] for r in rows)),
        **{
            a + "−" + b: rate(count[a] - count[b], n)
            for a, b in (("B2", "A"), ("B1", "A"), ("B2", "B1"), ("C", "B2"))
        },
        recall=rate(sum(r["A"] * r["B"] for r in rows), count["A"]),
        cf1_recovery=rate(sum(cf), len(cf)),
        cf1_n=len(cf),
        cf1_success=sum(cf),
        buckets=Counter("".join(str(r[k]) for k in count) for r in rows),
        errors=Counter(r["attribution"] for r in rows if not r["C"])
    )
