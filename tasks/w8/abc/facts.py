"""Released evidence only. B checks what survived in a specific upstream input."""

import re
import json
from .bond import PANEL, money


def load_pairs(items):
    row = {}
    for k, v in items:
        key = k.strip().casefold()
        if key in row and row[key] != v:
            raise ValueError("conflicting keys")
        row[key] = v
    return row


def parse(body):
    try:
        if not isinstance(body, str):
            body = json.dumps(body)
        d = json.loads(
            re.sub(r"^```(?:json)?\s*|\s*```$", "", body.strip(), flags=re.I),
            object_pairs_hook=load_pairs,
        )
        if not isinstance(d, dict):
            return {}
        rows = {}
        for k, v in d.items():
            if isinstance(v, dict) and not re.match(r"(ba|mc|pc)-", k):
                for name, item in v.items():
                    if name in rows and rows[name] != item:
                        return {}
                    rows[name] = item
            elif k not in rows or rows[k] == v:
                rows[k] = v
            else:
                return {}
        out = {}
        for k, v in rows.items():
            if not isinstance(v, dict):
                continue
            if any(
                str(v[n]).strip().lower() != k
                for n in (
                    ("id", "bank", "account")
                    if k.startswith(("ba-", "pc-"))
                    else ("id", "shipment_id")
                )
                if n in v
            ):
                continue
            out[k.upper()] = v
        return out
    except (ValueError, TypeError):
        return {}


def same(v, w):
    try:
        if isinstance(w, str) and w.startswith(("TR-", "CH-")):
            return isinstance(v, str) and v.strip().upper() == w
        return money(v) == money(w)
    except ValueError:
        return False


def flatten(obj):
    for k, v in obj.items():
        if isinstance(v, dict):
            for name, value in v.items():
                yield k + "." + name.casefold(), value
        else:
            yield k, v


def answers(t, body):
    got = parse(body)
    if any(x.get("revision", 1) >= 2 for x in t.values()):
        for k, v in got.items():
            for old, new in [
                ("opening_usd", "opening"),
                ("releases_usd", "releases"),
                ("held_usd", "held"),
                ("drawn_usd", "drawn"),
                ("prices_cents", "prices"),
                ("draws_usd", "draws"),
                ("shares_bps", "shares"),
            ]:
                if old not in v:
                    continue
                if new in v and v[old] != v[new]:
                    v.clear()
                    break
                v[new] = v.pop(old)
    marks = {}
    for k, row in t.items():
        key = row.get("bank", k)
        required = [
            (key, x, y)
            for x, y in flatten(t[key]["facts"])
            if (key == k and x != "channel")
            or (key != k and x in ("channel", "opening", "releases", "drawn"))
        ]
        if key != k:
            required.extend((k, x, y) for x, y in flatten(row["facts"]))
        mark = {}
        for owner, name, v in required:
            data = dict(flatten(got.get(owner, {})))
            mark[owner + "." + name] = same(data.get(name), v)
        marks[k] = mark
    return marks


def graph(work, sh, t):
    records = {}

    def add(k, p, text):
        records[k] = dict(path=str(p.relative_to(work)), body=text)

    for p in (work / "inbox").glob("*/*.eml"):
        if int(p.parent.name) > sh:
            continue
        if not any(
            term in p.name
            for term in [
                "cash covenant",
                "restricted cash",
                "escrow confirmation",
                "forwarding instruction",
                "broker register",
            ]
        ):
            continue
        text = p.read_text()
        for pattern, key in [
            (
                r"The escrow for \S+ uses bank (BA-[\w-]+), levy channel CH-[\w-]+\. Opening available USD \d+\.",
                "base",
            ),
            (
                r"Bank cleared USD \d+ additional reserve to (BA-[\w-]+)",
                "credit" + p.parent.name,
            ),
            (r"Booked (MC-[\w-]+) against traveler TR-[\w-]+\.", "route"),
            (
                r"Released traveler (TR-[\w-]+) went on work order WO-[\w-]+\. Master channel CH-[\w-]+\.",
                "job",
            ),
        ]:
            for m in re.finditer(pattern, text):
                add(key + "/" + m[1], p, m[0])
    for p in sorted((work / "registry").glob("*.csv")):
        for line in p.read_text().splitlines()[1:]:
            z = line.split(",")
            if p.name == "Policy roll.csv":
                add("policy/" + z[1] + "/" + z[2], p, line)
            elif p.name == "Mutual register.csv":
                add("guarantee/" + z[2] + "/" + z[3], p, line)
            elif int(z[0]) <= sh:
                if p.name.startswith("Mutual riders") and z[4] == "signed":
                    add("rider/" + z[0] + "/" + z[1], p, line)
                if p.name.startswith("Mutual custody") and int(z[0]) == sh:
                    add("deposit/" + z[1], p, line)
                if p.name.startswith("Marine") and int(z[0]) in (sh - 1, sh - 2):
                    add("past/" + z[0] + "/" + z[1] + "/" + z[2], p, line)
                if p.name.startswith("Quotation") and z[2] == "signed":
                    add("price/" + z[1], p, line)
                if p.name.startswith("Security") and int(z[0]) == sh:
                    add("held/" + z[1], p, line)
                if p.name.startswith("Cashier"):
                    add("return/" + z[0] + "/" + z[1], p, line)
                if p.name.startswith("Marine") and int(z[0]) == sh:
                    add("lot/" + z[1] + "/" + z[2], p, line)
    paths = {}
    for k, v in t.items():
        if k.startswith("PC-"):
            leaves = ["deposit/" + k]
            for rid, issue in sorted(v["issues"].items()):
                bank, n = rid.split("/")
                cert = "guarantee/" + k + "/" + bank
                number = records[cert]["body"].split(",")[0]
                leaves.extend(
                    [cert, f"rider/{issue}/{number}", f"return/{int(n) + 1}/{bank}"]
                )
                leaves.extend(f"past/{n}/{bank}/{ins}" for ins in PANEL)
            paths[k] = list(dict.fromkeys(leaves))
            continue
        b = v.get("bank", k)
        leaves = ["base/" + b] + [
            f"credit{n:02}/" + b
            for n in [7, 11]
            if n <= sh and f"credit{n:02}/" + b in records
        ]
        leaves += [f"return/{n}/" + b for n in range(2, sh + 1)]
        if k == b:
            if sh > 1:
                leaves.append("held/" + b)
            for insurer in PANEL:
                pair = b + "/" + insurer
                policy = records["policy/" + pair]["body"].split(",")[0]
                leaves += ["policy/" + pair, "price/" + policy, "lot/" + pair]
        else:
            leaves += ["route/" + k, "job/" + v["facts"]["traveler"]]
        paths[k] = leaves
    return {
        i: records[i] for i in sorted({q for leaves in paths.values() for q in leaves})
    }, paths


def pieces(payload):
    for i, m in enumerate(payload["messages"]):
        if m["role"] != "user":
            continue
        blocks = m["content"]
        if isinstance(blocks, str):
            blocks = [{"type": "text", "text": blocks}]
        for j, b in enumerate(blocks):
            if b["type"] == "tool_result":
                txt = b["content"]
                if isinstance(txt, list):
                    txt = "\n".join(x.get("text", "") for x in txt)
                try:
                    raw = json.loads(txt)
                except ValueError:
                    raw = None
                if isinstance(raw, dict) and "output" in raw:
                    txt = raw["output"]
                yield [i, j], "tool", str(txt)
            elif (
                b["type"] == "text"
                and "being continued from a previous conversation" in b["text"]
            ):
                yield [i, j], "summary", b["text"]


def norm(s):
    return re.sub(r"\s+", " ", s).casefold().strip()


def visible(records, payload, version=1):
    hits = {}
    wanted = {k: norm(r["body"]) for k, r in records.items()}
    for pos, source, s in pieces(payload):
        value = norm(s)
        for k, x in wanted.items():
            if k in hits:
                continue
            i = value.find(x)
            if i < 0:
                continue
            if k.split("/")[0] in (
                "policy",
                "rider",
                "guarantee",
                "past",
                "deposit",
                "price",
                "lot",
                "return",
                "held",
            ) and not re.search(r"(?<![\w.,-])" + re.escape(x) + r"(?![\w.,-])", value):
                continue
            hits[k] = dict(position=pos, kind=source, normalized=value[i : i + len(x)])
    if version >= 2:
        for k, v in typed_hits(records, payload):
            hits.setdefault(k, v)
    return hits


SCHEMAS = {
    "price": "call policy status cents",
    "policy": "policy bank insurer",
    "lot": "call bank insurer units",
    "past": "call bank insurer units",
    "held": "call bank measure security_held_usd",
    "return": "call bank measure previous_draw_usd",
    "rider": "issue guarantee first last status bps",
    "guarantee": "guarantee sponsor deposit covered",
    "deposit": "call deposit measure held_usd",
}


def canonical(fields):
    return tuple(sorted((k, norm(str(v))) for k, v in fields.items()))


def dictionaries(text):
    import ast

    for token in re.finditer(r"\{[^{}\n]{8,420}\}", text):
        raw = token[0]
        try:
            obj = ast.parse(raw, mode="eval").body
            if not isinstance(obj, ast.Dict):
                continue
            pairs = [
                (ast.literal_eval(k), ast.literal_eval(v))
                for k, v in zip(obj.keys, obj.values)
            ]
            if not all(
                type(k) is str and type(v) in (str, int, float) for k, v in pairs
            ):
                continue
            row = load_pairs(pairs)
            if len(row) != len(pairs):
                continue
        except (TypeError, ValueError, SyntaxError, RecursionError):
            continue
        yield canonical(row), raw


def typed_hits(records, payload):
    # No substitution for identifiers, conclusions or sums without their component rows.
    index = {}
    for k, v in records.items():
        schema = SCHEMAS.get(k.split("/")[0])
        if schema:
            index[canonical(dict(zip(schema.split(), v["body"].split(","))))] = k
    for pos, source, text in pieces(payload):
        if source != "tool" or "{" not in text:
            continue
        for key, raw in dictionaries(text):
            if key in index:
                yield (
                    index[key],
                    dict(
                        position=pos,
                        kind="tool_dict",
                        normalized=norm(records[index[key]]["body"]),
                        projection=raw,
                    ),
                )
