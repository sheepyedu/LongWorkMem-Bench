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


def choices(v):
    """Order and delimiters have no operational meaning. Duplicate, conflicting or unlabelled trips are invalid."""
    from .network import booking, TEAMS

    if isinstance(v, dict):
        parts = list(v.items())
    elif isinstance(v, str):
        if v.strip().casefold() == "none":
            return "none"
        parts = [re.split(r"\s*[:=]\s*", x.strip()) for x in re.split(r"[,|;]", v)]
    else:
        return None
    values = {}
    for pair in parts:
        if len(pair) != 2:
            return None
        k, n = pair
        if (
            not isinstance(k, str)
            or k.title() not in TEAMS
            or not re.fullmatch("[0-9]{1,3}", str(n))
            or k.title() in values
        ):
            return None
        values[k.title()] = int(n)
    return booking(values)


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
            if k == "choices":
                v = choices(v)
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
    if "shift" in got and str(got["shift"]).upper() not in (
        p["round"],
        str(int(p["round"][1:])),
    ):
        return set()
    if identifiers(got) - {p["object"]}:
        return set()
    return {name for name, v in p["facts"].items() if equivalent(v, got.get(name))}


def extract(text, points):
    """Read exact keyed worksheets, including nested records, without executing scripts."""
    import csv
    from ..abc.measure import parse
    from ..common import encode

    # Reading line numbers are client decoration, never part of the evidence.
    text = re.sub(r"(?m)^[ \t]*\d+[→\t]", "", text)
    # A duplicate case key must not be rescued by separately scanning its children.
    import json

    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise KeyError
        return dict(pairs)

    try:
        json.loads(text, object_pairs_hook=unique)
    except KeyError:
        return
    except (ValueError, RecursionError):
        pass
    openings = []

    def unpack(obj, outer=None):
        if not isinstance(obj, dict):
            return
        ids = identifiers(unwrap(obj))
        if outer in points:
            ids.add(outer)
        if len(ids) != 1:
            return
        key = next(iter(ids))
        if key in points and any(k in points[key]["facts"] for k in unwrap(obj)):
            yield key, obj, encode(obj).decode()

    for m in re.finditer(r"[{}]", text):
        if m[0] == "{":
            openings.append(m.start())
            continue
        if not openings:
            continue
        a = openings.pop()
        chunk = text[a : m.end()]
        if len(chunk) > 8192:
            continue
        lead = re.search(
            r"""([A-Za-z0-9/-]{3,32})["']?\s*[:=]?\s*$""", text[max(0, a - 55) : a]
        )
        outer = lead[1] if lead else None
        if outer in ("facts", "worksheet", "values", "choices"):
            continue
        if outer not in points and not any(k in chunk for k in points):
            continue
        obj = parse(chunk)
        if not obj:
            try:
                root = ast.parse(chunk, mode="eval").body
                if any(
                    len(n.keys) != len(ast.literal_eval(n))
                    or not all(isinstance(k, str) for k in ast.literal_eval(n))
                    for n in ast.walk(root)
                    if isinstance(n, ast.Dict)
                ):
                    continue
                obj = ast.literal_eval(root)
                if not isinstance(obj, dict):
                    continue
                encode(obj)
            except (SyntaxError, ValueError, TypeError, RecursionError, OverflowError):
                continue
        yield from unpack(obj, outer)
    header = None
    for line in text.splitlines():
        if not line.strip():
            header = None
            continue
        if header is None:
            delimiter = "\t" if "\t" in line else "," if "," in line else "|"
        try:
            raw = line.strip()
            if delimiter == "|":
                raw = raw.strip("|")
            bits = [
                x.strip()
                for x in next(csv.reader([raw], delimiter=delimiter, strict=True))
            ]
        except (csv.Error, StopIteration):
            header = None
            continue
        if len(bits) < 2:
            header = None
        elif bits[0] in IDENTITY:
            header = bits if len(set(bits)) == len(bits) else None
        elif header and len(bits) == len(header) and bits[0] in points:
            record = dict(zip(header, bits))
            if identifiers(record) == {bits[0]}:
                yield bits[0], record, line
        elif not all(re.fullmatch(r":?-+:?", x) for x in bits):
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
FIELDS |= {"notify", "bond", "crew", "care"}
FIELDS |= {"correct_" + s for s in FIELDS}


def fields(data):
    if isinstance(data, dict):
        from .run import normalize

        data = normalize(encode({"EDR-0": data}).decode()).get("EDR-0", data)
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

    from ..v6.sensitivity import equivalents, bound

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
