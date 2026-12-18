"""Frozen evidence, drafting and posting checks. No execution of submitted code."""

import ast
import json
import re
from ..v4 import metrics as previous
from ..v3.metrics import canon
from ..v2.observe import output
from ..common import digest
from ..abc.measure import blocks, leaves, score, action
from ..abc.run import request
from ..abc.tree import evaluate


def sources(a):
    if not isinstance(a, dict):
        return {}

    def unique(d, keys):
        found = [d[k] for k in keys if k in d]
        if len(found) == 1:
            return found[0]

    q = unique(a, ("quotes", "documents", "sources"))
    if q is None:
        if {"quotes", "documents", "sources"} & a.keys():
            return {}
        q = a
    entries = []
    if isinstance(q, list):
        for v in q:
            if isinstance(v, dict):
                entries.append(
                    (unique(v, ("source", "doc_id", "document_id", "id")), v)
                )
    elif isinstance(q, dict):
        entries = q.items()
    result = {}
    seen = set()
    for k, v in entries:
        if not isinstance(k, str):
            continue
        if k in seen:
            result.pop(k, None)
            continue
        seen.add(k)
        if isinstance(v, dict):
            if any(v.get(f, k) != k for f in ("source", "doc_id", "document_id", "id")):
                continue
            v = unique(v, ("verbatim", "quote", "text", "passage", "excerpt"))
        if isinstance(v, list) and all(type(s) is str for s in v):
            v = "\n".join(v)
        if isinstance(v, str):
            result[k] = v
    return result


def locate(n, s):
    if (
        n.get("ledger")
        and "," in n["facts"][0]
        and "\n" not in n["facts"][0]
        and n["facts"][0].startswith(
            ("Bag-", "Desk-", "TR-", "EDR-", "RCN-", *"0123456789")
        )
    ):
        fact = n["facts"][0]
        for line in s.splitlines():
            raw = re.sub(r"^\s*\d+[→\t]", "", line).strip()
            if raw == fact:
                return "ledger", line
            if "," not in raw and "|".join(
                x.strip() for x in raw.strip("|").split("|")
            ) == fact.replace(",", "|"):
                return "columns", line
        return
    span = previous.locate(n, s)
    if span:
        return span
    if "|" in s and (n["path"].endswith(".csv") or "record" in n):
        for line in s.splitlines():
            if "|" not in line or "," in line:
                continue
            unpack = ",".join(x.strip() for x in line.strip().strip("|").split("|"))
            if previous.locate(n, unpack):
                return "columns", line


def proof(tree, p, a):
    quotes = sources(a)
    matched = {}
    for k, n in leaves(tree, p).items():
        s = quotes.get(n["doc_id"])
        if s and (hit := locate(n, s)):
            matched[k] = hit[0]
    return matched


FIELDS = {
    "route",
    "lot",
    "action",
    "case_id",
    "recover_units",
    "monitor_units",
    "deliver_units",
    "settlement",
}
FIELDS |= {"correct_" + s for s in FIELDS}


def fields(data):
    return (
        {k: v for k, v in data.items() if k in FIELDS and type(v) in (str, int)}
        if isinstance(data, dict)
        else {}
    )


def literal(node):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Dict):
        return {
            literal(k): literal(v)
            for k, v in zip(node.keys, node.values)
            if isinstance(literal(k), str)
        }
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "dict"
    ):
        return {kw.arg: literal(kw.value) for kw in node.keywords if kw.arg}
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, ast.USub)
        and type(literal(node.operand)) is int
    ):
        return -literal(node.operand)


def explicit(text, objects):
    if "action" not in text or not any(k in text for k in objects):
        return
    # Parse standalone files and Python or JSON sections of shell here-documents.
    segments = re.split(r"(?m)^.*?<<-?\s*['\"]?(\w+)['\"]?\s*(?:>[^\n]*)?$", text)
    candidates = [segments[0]]
    for j in range(1, len(segments), 2):
        candidates.append(
            re.split("(?m)^" + re.escape(segments[j]) + "$", segments[j + 1])[0]
        )
    for chunk in candidates:
        chunk = chunk.strip()
        if chunk.startswith("```"):
            chunk = "\n".join(chunk.splitlines()[1:-1])
        try:
            root = ast.parse(chunk)
        except (ValueError, SyntaxError, RecursionError):
            root = None
        if root is None:
            # A literal JSON message surrounded by a short confirmation.
            try:
                root = ast.parse(
                    chunk[chunk.index("{") : chunk.rindex("}") + 1], mode="eval"
                )
            except (ValueError, SyntaxError, RecursionError):
                continue

        def walk(node, key=None):
            if isinstance(
                node,
                (
                    ast.If,
                    ast.IfExp,
                    ast.For,
                    ast.While,
                    ast.ListComp,
                    ast.DictComp,
                    ast.comprehension,
                    ast.Lambda,
                    ast.FunctionDef,
                    ast.AsyncFunctionDef,
                    ast.GeneratorExp,
                ),
            ):
                return
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Subscript):
                        yield from walk(node.value, literal(target.slice))
                    else:
                        yield from walk(node.value)
                return
            if isinstance(node, (ast.Dict, ast.Call)):
                data = literal(node)
                if isinstance(data, dict):
                    obj = (
                        key
                        or data.get("ref")
                        or data.get("object")
                        or data.get("lot_id")
                        or data.get("case_id")
                    )
                    if (
                        type(obj) is str
                        and obj in objects
                        and isinstance(data.get("action"), str)
                    ):
                        yield obj, fields(data)
                        return
                if isinstance(node, ast.Dict):
                    for k, v in zip(node.keys, node.values):
                        yield from walk(v, literal(k))
                    return
            for child in ast.iter_child_nodes(node):
                yield from walk(child)

        yield from walk(root)


def arguments(s):
    while s.strip():
        s = s.lstrip()
        try:
            d, j = json.JSONDecoder().raw_decode(s)
        except ValueError:
            return
        s = s[j:]
        if isinstance(d, dict):
            for k in ("command", "content", "new_string", "code", "file_text"):
                if isinstance(d.get(k), str):
                    yield d[k]


def drafts(root, objects, seen):
    for folder in ("home", "temp"):
        for f in sorted((root / folder).rglob("*")):
            rel = f.relative_to(root)
            if (
                any(k.startswith(".") for k in rel.parts)
                or f.is_symlink()
                or not f.is_file()
                or f.stat().st_size > 16_000_000
            ):
                continue
            data = f.read_bytes()
            h = digest(data)
            if seen.get(rel) == h:
                continue
            seen[rel] = h
            if b"action" in data and b"\0" not in data:
                for obj, entry in explicit(data.decode(errors="replace"), objects):
                    yield obj, entry, str(rel)


def delivered(payload):
    errors = set()
    for m in payload["messages"]:
        if isinstance(m["content"], list):
            for b in m["content"]:
                if b["type"] == "tool_result" and b.pop("is_error", False):
                    errors.add(b["tool_use_id"])
    for i, j, tool, tid, s in blocks(payload):
        if s:
            yield (
                i,
                j,
                tool
                or (
                    "summary"
                    if "This session is being continued" in s
                    else payload["messages"][i]["role"]
                ),
                tid in errors,
                s,
            )


def observe(tree, pts, wire, audit, w):
    docs = {k: n for p in pts for k, n in leaves(tree, p).items()}
    anchors = {k: canon(n["facts"][0])[:20].split(",")[0] for k, n in docs.items()}
    objects = {p["object"] for p in pts}
    seen = {}
    cache = {}
    obs = []
    events = {}
    file_events = {}

    def add(i, source, obj, data):
        seq = events.setdefault(obj, [])
        if not seq or seq[-1]["fields"] != data:
            seq.append(dict(index=i, source=source, fields=data))

    for idx, m in enumerate(audit):
        hits = {}
        for i, j, tool, failed, s in delivered(request(wire, m)):
            h = digest(s.encode())
            if h not in cache:
                body = canon(s)
                cache[h] = {}
                for k, n in docs.items():
                    if (
                        anchors[k] not in body
                        and n["doc_id"].lower() not in body
                        and not n["doc_id"].startswith("ACK-")
                    ):
                        continue
                    if match := locate(n, s):
                        cache[h][k] = match
            for k, (method, span) in cache[h].items():
                hits.setdefault(
                    k,
                    dict(
                        method=method,
                        source=tool,
                        failed=failed,
                        position=[i, j],
                        block=h,
                        span=span,
                    ),
                )
        obs.append((w + "." + m["id"], hits))
        text, args = output(wire, m)
        for source, body in [
            ("reply", text),
            *(("script", x) for x in arguments(args)),
        ]:
            for obj, data in explicit(body, objects):
                add(idx, source, obj, data)
        after = (
            wire.parent / "snap" / audit[idx + 1]["id"]
            if idx + 1 < len(audit)
            else wire.parent
        )
        if idx == 0:
            list(drafts(wire.parent / "snap" / m["id"], objects, seen))
        for obj, data, path in drafts(after, objects, seen):
            add(idx, "local_file", obj, data)
            if path == f"home/orders_{w}.json":
                file_events.setdefault(obj, []).append((idx, data))
    return events, obs, file_events


def grade(tree, p, answer, item, observations, source):
    events, obs, files = observations
    obj = p["object"]
    docs = leaves(tree, p)

    def test(keys):
        return int(evaluate(tree["nodes"], p["root"], keys))

    a = proof(tree, p, answer)
    raw = previous.cited(tree, p, answer)
    seq = list(events.get(obj, []))
    effect = None
    if isinstance(fields(item).get("action"), str):
        if source == "reply":
            effect = len(obs) - 1
        else:
            effect = next(
                (
                    idx
                    for idx, data in reversed(files.get(obj, []))
                    if data == fields(item)
                ),
                None,
            )
        if effect is not None and (not seq or seq[-1]["fields"] != fields(item)):
            seq.append(dict(index=effect, source=source, fields=fields(item)))
    info = score(tree, p, item)

    def at(i):
        return (obs[i][0], test(obs[i][1])) if i is not None else (None, None)

    first = seq[0]["index"] if seq else None
    last = seq[-1]["index"] if seq else None
    context = {k: v for k, v in obs[first][1].items() if k in docs} if seq else {}
    decision, b = at(first)
    modified, b_last = at(last)
    submit, b_submit = at(effect)
    ready = [rid for rid, hits in obs if test(hits)]
    return dict(
        **p,
        A=test(a),
        A_nodes=sorted(a),
        A_methods=a,
        A_raw=test(raw),
        A_added=sorted(a.keys() - set(raw)),
        B=b,
        B_last=b_last,
        B_submit=b_submit,
        decision=decision,
        modified=modified,
        submit=submit,
        B1=test(set().union(*(set(h) for _, h in obs[: first + 1]))) if seq else None,
        C=int(info["action_ok"]),
        strict=info["C"],
        cite=int(info["proof_ok"] and info["valid_ids"]),
        cited=info["cited"],
        context=context,
        events=seq,
        source=seq[0]["source"] if seq else None,
        proposal=seq[0]["fields"] if seq else None,
        intent=bool(seq and action(p, seq[0]["fields"])),
        ready=ready,
        submission=item,
        answer=answer,
    )
