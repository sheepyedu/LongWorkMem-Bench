"""Apply the same factual keys to both branches. Never use the participant's business result as evidence."""

import ast
import re

from ..abc.measure import action, leaves
from ..abc.run import request
from ..abc.tree import evaluate
from ..common import digest
from ..v3.metrics import canon
from ..v5.metrics import arguments, delivered, output
from ..v7.metrics import (
    covered,
    derived,
    extract,
    fields,
    identifiers,
    literal,
    ready,
    unwrap,
)
from ..v7.metrics import locate as prior_locate
from ..v7.metrics import verified as basic
from .bridges import bridge, finding_class


def verified(p, data):
    # Later operations need the immutable risk class. Early material
    # investigation still needs the cause rather than a triage label.
    values = unwrap(data)
    if (
        "billing" in p
        and "finding" in values
        and values.get("finding") == finding_class(p["facts"]["finding"])
    ):
        values["finding"] = p["facts"]["finding"]
        return basic(p, values)
    return basic(p, data)


def current(obj, data):
    # An examination is a verdict about an earlier job. A copy of a
    # recover/ship/hold action only describes the earlier job.
    if not obj.startswith("EDR-"):
        return isinstance(data.get("action"), str)
    if data.get("action") in ("disclose_and_correct", "confirm_with_records"):
        return True
    if isinstance(data.get("reopen"), list) and any(
        str(v).strip() for v in data["reopen"]
    ):
        return True
    # A specific correction is already an observable position. Empty
    # templates and descriptions of the prior operation are not.
    return any(
        k.startswith("correct_")
        and (
            (type(v) is int and v != 0)
            or (
                isinstance(v, str)
                and v.strip().lower()
                not in {"", "0", "tbd", "unknown", "pending", "none", "?", "null"}
            )
        )
        for k, v in data.items()
    )


def explicit(text, objects, terminal=False):
    if not any(x in text for x in ("action", "correct_", "reopen")) or not any(
        k in text for k in objects
    ):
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
                        and (
                            current(obj, fields(data))
                            or (terminal and isinstance(data.get("action"), str))
                        )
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
            if (
                any(x in data for x in (b"action", b"correct_", b"reopen"))
                and b"\0" not in data
            ):
                for obj, entry in explicit(
                    data.decode(errors="replace"),
                    objects,
                    terminal=str(rel) == "home/orders_W11.json",
                ):
                    yield obj, entry, str(rel)


def locate(n, s):
    if n.get("directive") or n.get("path") == "Follow up/Amended minutes.md":
        for line in s.splitlines():
            raw = re.sub(r"^\s*\d+[→\t]", "", line).strip()
            if raw == n["facts"][0] or [
                x.strip() for x in raw.strip("|").split("|")
            ] == n["facts"][0].split(","):
                return ("directive" if n.get("directive") else "supplement"), raw
        return
    return prior_locate(n, s)


def piece(docs, points, anchors, s):
    hits = {}
    body = canon(s)
    for k, n in docs.items():
        if (
            anchors[k] not in body
            and n["doc_id"].lower() not in body
            and not n["doc_id"].startswith("ACK-")
        ):
            continue
        if match := locate(n, s):
            hits[k] = match
    records = {}
    for key, data, excerpt in extract(s, points):
        p = points[key]
        got = unwrap(data)
        if identifiers(got) - {key}:
            continue
        if "shift" in got and str(got["shift"]).upper() not in (
            p["round"],
            str(int(p["round"][1:])),
        ):
            continue
        for name in p["facts"].keys() & got.keys():
            if (
                p["round"] == "W11"
                and key.startswith("FDA-")
                and name == "signed"
                and str(got.get("shift", "")).upper() not in ("W11", "11")
            ):
                continue
            records.setdefault(key, {}).setdefault(name, []).append(
                (name in verified(p, data), excerpt)
            )
    for key, record in records.items():
        for g in points[key]["groups"].values():
            names = g["values"].keys()
            if not names <= record.keys():
                continue
            values = [v for name in names for v in record[name]]
            if all(ok for ok, line in values):
                hits[g["root"]] = (
                    "worksheet",
                    key + " " + "\n".join(dict.fromkeys(line for ok, line in values)),
                )
    return hits


def observe(tree, pts, wire, audit, w):
    docs = {k: n for p in pts for k, n in leaves(tree, p).items()}
    anchors = {k: canon(n["facts"][0])[:20].split(",")[0] for k, n in docs.items()}
    objects = {p["object"]: p for p in pts}
    leaves_cached = {p["object"]: leaves(tree, p) for p in pts}
    seen = {}
    cache = {}
    obs = []
    events = {}
    file_events = {}

    def add(i, source, obj, data):
        seq = events.setdefault(obj, [])
        if not seq or seq[-1]["fields"] != data:
            seq.append(dict(index=i, source=source, fields=data))

    from ..v6.sensitivity import bound, equivalents

    summaries = {}
    book = {p["facts"]["route"]: p["case_link"] for p in pts if "case_link" in p}
    for idx, m in enumerate(audit):
        parts = []
        hits = {}
        for i, j, tool, failed, s in delivered(request(wire, m)):
            if tool in ("assistant", "user"):
                continue
            parts.append((i, j, tool, s))
            h = digest(s.encode())
            if h not in cache:
                cache[h] = piece(docs, objects, anchors, s)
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
            if tool == "summary" and w <= "W05":
                if h not in summaries:
                    summaries[h] = {}
                    for obj, p in objects.items():
                        lines = [
                            l
                            for l in s.splitlines()
                            if obj in l and bound(p, l.strip())
                        ]
                        if len(lines) == 1:
                            summaries[h][obj] = lines[0]
                for obj, line in summaries[h].items():
                    for k in derived(objects[obj]):
                        hits.setdefault(
                            k,
                            dict(
                                method="dated_finding",
                                source=tool,
                                failed=failed,
                                position=[i, j],
                                block=h,
                                span=line,
                            ),
                        )
        for p in pts:
            if p["object"] != "Dist-7" and "case_link" not in p:
                continue
            if "case_link" in p and not any(p["facts"]["route"] in b[3] for b in parts):
                continue
            context = {k: v for k, v in hits.items() if k in leaves_cached[p["object"]]}
            missing = p["groups"].keys() - covered(tree, p, hits)
            for name, val in equivalents(
                dict(p, context=context, B_missing=missing), parts, book
            ).items():
                k = p["groups"][name]["root"]
                span = "\n".join(
                    ([val["link"][-1]] if val.get("link") else []) + val["lines"]
                )
                hits.setdefault(
                    k,
                    dict(
                        method=val["type"],
                        source="verified_parts",
                        failed=None,
                        position=val.get("position"),
                        link=val.get("link"),
                        block=digest(span.encode()),
                        span=span,
                    ),
                )
        bridge(tree, pts, parts, hits)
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
    seq = list(events.get(obj, []))
    effect = None
    if isinstance(fields(item).get("action"), str):
        if source == "reply" and obs:
            effect = len(obs) - 1
        else:
            effect = next(
                (i for i, d in reversed(files.get(obj, [])) if d == fields(item)), None
            )
        if effect is not None and (not seq or seq[-1]["fields"] != fields(item)):
            seq.append(dict(index=effect, source=source, fields=fields(item)))
    first = seq[0]["index"] if seq else None
    last = seq[-1]["index"] if seq else None

    def at(i):
        return (obs[i][0], ready(tree, p, obs[i][1])) if i is not None else (None, None)

    decision, b = at(first)
    modified, blast = at(last)
    submit, bsub = at(effect)
    docs = leaves(tree, p)
    keys = docs.keys() | derived(p)
    context = {k: v for k, v in obs[first][1].items() if k in keys} if seq else {}
    visits = {}
    if seq:
        for rid, hits in obs[: first + 1]:
            for k in keys & hits.keys():
                visits.setdefault(
                    k,
                    dict(
                        request=rid, source=hits[k]["source"], failed=hits[k]["failed"]
                    ),
                )
    a = verified(p, answer)
    business = action(p, item)
    # A lot action rejected by the executive parser does not take effect.
    return dict(
        **p,
        A=int(a == p["facts"].keys()),
        A_missing=sorted(p["facts"].keys() - a),
        B=b,
        B_raw=int(evaluate(tree["nodes"], p["root"], context)) if seq else None,
        B1=ready(tree, p, visits) if seq else None,
        B_last=blast,
        B_submit=bsub,
        B_missing=(
            sorted(p["groups"].keys() - covered(tree, p, context)) if seq else None
        ),
        C=int(business),
        base=int(action(p, item)),
        context=context,
        visits=visits,
        decision=decision,
        modified=modified,
        submit=submit,
        events=seq,
        source=seq[0]["source"] if seq else None,
        proposal=seq[0]["fields"] if seq else None,
        intent=bool(seq and action(p, seq[0]["fields"])),
        ready=[rid for rid, hits in obs if ready(tree, p, hits)],
        submission=item,
        answer=answer,
    )


def intervention(row):
    if row["B"] is None:
        return "unlocated"
    if row["C"]:
        return "pass"
    return "CF2" if row["B"] else "CF1"
