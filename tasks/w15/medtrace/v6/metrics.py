"""Apply the same factual keys to both branches. Never use the participant's business result as evidence."""

import ast, re
from ..v5.metrics import delivered, arguments, output, locate as original
from ..v3.metrics import canon
from ..abc.measure import leaves, action
from ..abc.run import request
from ..abc.tree import evaluate
from ..common import digest, encode


def equivalent(expected, value):
    if type(expected) is int:
        if type(value) is bool:
            return False
        if isinstance(value, str) and re.fullmatch("[+-]?[0-9]{1,14}", value.strip()):
            value = int(value)
        return type(value) is int and value == expected
    return isinstance(value, str) and value.strip().casefold() == expected.casefold()


def unwrap(obj):
    if not isinstance(obj, dict):
        return {}
    parts = [obj] + [
        obj[k] for k in ("facts", "values", "worksheet") if isinstance(obj.get(k), dict)
    ]
    result = {}
    for part in parts:
        for k, v in part.items():
            if not isinstance(k, str):
                continue
            k = k.strip().lower()
            if k in ("assay", "fit", "signed") and str(v).casefold() in (
                "true",
                "false",
                "yes",
                "no",
            ):
                v = int(str(v).casefold() in ("true", "yes"))
            if k in result and result[k] != v:
                result[k] = None
            else:
                result[k] = v
    return result


IDENTITY = ("ref", "object", "docket_id", "id", "rcn", "edr", "case_id")


def identifiers(data):
    return {str(data[k]) for k in IDENTITY if k in data}


def verified(p, data):
    got = unwrap(data)
    if identifiers(got) - {p["object"]}:
        return set()
    return {name for name, v in p["facts"].items() if equivalent(v, got.get(name))}


def extract(text, points):
    # Bounded data-only parser. The exact case must be in the record or its own outer key.
    for m in re.finditer(r"\{[^{}]{1,2600}\}", text):
        chunk = m.group()
        if not any(
            s in chunk
            for s in (
                "finding",
                "gross",
                "exposure",
                "implanted",
                "prior_",
                "team",
                "scope",
                "escrow",
            )
        ):
            continue
        try:
            parsed = ast.parse(chunk, mode="eval").body
            if not isinstance(parsed, ast.Dict):
                continue
            obj = ast.literal_eval(parsed)
            if len(parsed.keys) != len(obj) or not all(isinstance(k, str) for k in obj):
                continue
        except (SyntaxError, ValueError, TypeError, RecursionError):
            continue
        lead = re.search(
            r"""([A-Za-z0-9/-]{3,32})["']?\s*[:=]?\s*$""",
            text[max(0, m.start() - 55) : m.start()],
        )
        ids = identifiers(unwrap(obj))
        if lead and lead[1] in points:
            ids.add(lead[1])
        if len(ids) != 1 or "action" in obj:
            continue
        key = next(iter(ids))
        if key in points:
            yield key, obj, chunk
    # Tables that preserve all column names. Don't infer missing columns or rows.
    header = None
    for line in text.splitlines():
        bits = [x.strip() for x in re.split("[,|\t]", line.strip().strip("|"))]
        if len(bits) < 3:
            header = None
            continue
        if bits[0] in ("id", "object", "ref", "rcn", "edr", "case_id", "docket_id"):
            header = (
                bits if len(set(bits)) == len(bits) and "action" not in bits else None
            )
        elif header and len(bits) == len(header) and bits[0] in points:
            record = dict(zip(header, bits))
            if identifiers(record) == {bits[0]}:
                yield bits[0], record, line
        else:
            header = None


def derived(p):
    return {v["root"] for v in p["groups"].values()}


def covered(tree, p, hits):
    return {
        name
        for name, v in p["groups"].items()
        if v["root"] in hits or evaluate(tree["nodes"], v["root"], hits)
    }


def ready(tree, p, hits):
    return int(len(covered(tree, p, hits)) == len(p["groups"]))


def locate(n, s):
    if n.get("heading"):
        # The original heading and its opening line must belong to the same message.
        raw = re.sub(r"(?m)^\s*\d+[→\t]", "", s)
        for part in re.split(
            r"(?im)(?=^(?:# |subject:|(?:x-)?document[ -]id[: ]))", raw
        ):
            if part.startswith(n["heading"]) and all(
                canon(f) in canon(part) for f in n["facts"]
            ):
                return "bound", n["heading"] + "\n" + "\n".join(n["facts"])
        return
    if not n.get("mutual"):
        return original(n, s)
    # Never match an amount by prefix. Retain full row identity for a schedule.
    fact = n["facts"][0]
    if n["path"].endswith(".csv"):
        lines = {re.sub(r"^\s*\d+[→\t]", "", v).strip() for v in s.splitlines()}
        if all(v in lines for v in fact.splitlines()):
            return "contract", fact
    elif canon(fact) in canon(s):
        return "terms", fact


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
    for key, data, excerpt in extract(s, points):
        p = points[key]
        ok = verified(p, data)
        for g in p["groups"].values():
            if (
                p["round"] == "W11"
                and key.startswith("FDA-")
                and "signed" in g["values"]
                and data.get("shift") != "W11"
            ):
                continue
            if ok >= g["values"].keys():
                hits[g["root"]] = ("worksheet", key + " " + excerpt)
    return hits


FIELDS = {
    "route",
    "lot",
    "action",
    "case_id",
    "recover_units",
    "monitor_units",
    "deliver_units",
    "settlement",
    "reopen",
}
FIELDS |= {"notify", "bond"}
FIELDS |= {"correct_" + s for s in FIELDS}


def fields(data):
    return (
        {
            k: v
            for k, v in data.items()
            if k in FIELDS
            and (
                type(v) in (str, int)
                or k == "reopen"
                and isinstance(v, list)
                and all(type(x) is str for x in v)
            )
        }
        if isinstance(data, dict)
        else {}
    )


def literal(node):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.List):
        return [literal(x) for x in node.elts]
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


def observe(tree, pts, wire, audit, w):
    docs = {k: n for p in pts for k, n in leaves(tree, p).items()}
    anchors = {k: canon(n["facts"][0])[:20].split(",")[0] for k, n in docs.items()}
    objects = {p["object"]: p for p in pts}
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
            if tool in ("assistant", "user"):
                continue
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
