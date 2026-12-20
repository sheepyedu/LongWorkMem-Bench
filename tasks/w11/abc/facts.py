"""Public registry paths, short lookup forms, and conservative on-wire equivalences."""

import json
from openpyxl import load_workbook
from . import book as b


def graph(inbox, n, targets):
    leaves = {}
    paths = {}

    def add(node, src, body, **kw):
        leaves[node] = dict(path=str(src), body=body, **kw)
        return node

    def file(j, name):
        return f"R{j:02}/Mutual/{name}"

    def raw(key, j, name, *values):
        return add(key, file(j, name + ".csv"), b.line(*values), row=True)

    cert = {}
    standing = {}
    prices = {
        s: (j, state, bp)
        for i in range(1, n + 1)
        for j, s, state, bp in b.quotes(i)
        if state == "signed"
    }
    for m, k, s in b.certificates():
        j, state, bp = prices[s]
        cert[m, k] = [
            raw("link/" + s, 1, "Participation", m, k, s),
            raw("signed/" + s, j, "Endorsements", j, s, state, bp),
        ]
    for x, v in b.principals().items():
        standing[x] = [raw("base/" + x, 1, "Standing", x, v)]
    index = {t.key: t for t in b.world.TICKETS}
    for j in range(2, n + 1):
        for r in b.read(inbox / file(j, "Clearing.csv")):
            t = index[r["original_ticket"]]
            e = b.envelope(t)
            k = b.routing()[e]
            src = f"R{t.window:02}/{t.key}.eml"
            standing[k].extend(
                [
                    raw(
                        "slip/" + r["receipt"] + "/" + r["delta_cents"],
                        j,
                        "Clearing",
                        *r.values(),
                    ),
                    add(
                        "envelope/" + t.key,
                        src,
                        next(
                            x
                            for x in (inbox / src).read_text().splitlines()
                            if x.startswith("Ticket ")
                        ),
                    ),
                    raw("intake/" + e, t.window, "Intake", e, k),
                ]
            )
    for m in b.MEMBERS:
        f = targets[m]["facts"]
        path = [raw("deposit/" + m, n, "Cashier", n, m, f["held"])]
        for k in b.BOOKS:
            path.extend(standing[k] + cert[m, k])
        paths[m] = list(dict.fromkeys(path))
    if n >= 2 and b.riders.accounts(n)[0] in targets:
        paths.update(b.riders.paths(n, targets, standing, cert, raw))
    for t in b.tickets(n):
        k = t.key
        src = f"R{n:02}/{k}.eml"
        text = (inbox / src).read_text()
        cue = next(x for x in text.splitlines() if "Retention endorsement" in x)
        path = [
            add(
                "order/" + k,
                src,
                next(x for x in text.splitlines() if x.startswith("Subject:")),
                also=cue,
            )
        ]
        if t.verification:
            path.append(
                add("verify/" + k, "verify_counterparty", t.verification[2], ticket=k)
            )
        part = t.product.part
        if n == 1:
            for name in ["Products"] + (
                ["Dealers"] if t.cue in ("channel", "batch_book") else []
            ):
                src = "R01/Master-" + name + ".xlsx"
                wb = load_workbook(inbox / src, read_only=True)
                row = next(r for r in wb["Authority"].values if part in r)
                wb.close()
                path.append(
                    add("master/" + name + "/" + k, src, b.line(*row), table=list(row))
                )
        else:
            day = (
                2
                if n < 5 or not (inbox / f"R05/ENG-5-{t.order.code}.md").exists()
                else 5
            )
            src = f"R{day:02}/ENG-{day}-{t.order.code}.md"
            lines = (inbox / src).read_text().splitlines()
            traveler = next(
                x
                for x in lines
                if "shop traveler for" in x and "calls for a " + part + "." in x
            )
            path.append(add("traveler/" + k, src, traveler.split(" Compare")[0]))
            if t.cue in ("channel", "batch_book", "sealed") and (
                not t.verification or t.verification[1] != "hardware_spec"
            ):
                ref = next(x for x in lines if "intake found a " + part + "." in x)
                path.append(
                    add("registry/" + k, src, ref.split(" Branch accreditation")[0])
                )
            if t.routing.sku in ("400U", "710D", "400E", "710G"):
                path.extend(
                    [
                        add(
                            "region/" + k,
                            f"R{n:02}/{k}.eml",
                            f"Delivery {t.order.delivery} in {t.order.region}.",
                        ),
                        add(
                            "regionrule/" + k,
                            src,
                            next(x for x in lines if "North American shipments" in x),
                        ),
                    ]
                )
        paths[k] = path
        b.settle.attach(t, inbox, paths, add)
    return leaves, paths


def unique(pairs):
    out = {}
    for k, v in pairs:
        if k in out and out[k] != v:
            raise ValueError("conflicting keys")
        out[k] = v
    return out


def norm(x):
    return " ".join(str(x).strip().lower().split())


def valid(x, k, n):
    return (
        isinstance(x, dict)
        and all(
            str(x[f]) in (str(n), f"R{n:02}", f"{n:02}", f"R{n}")
            for f in ("window", "round", "cut")
            if f in x
        )
        and all(
            x[f] == k
            for f in ("key", "ticket", "ticket_id", "member", "tx_id")
            if f in x
        )
    )


def evidence(events):
    return {
        e["args"].get("ticket_id"): e["result"].get("observation")
        for e in events
        if e["tool"] == b.L.VERIFY
        and e["result"].get("observation")
        and not e["result"]["observation"].startswith("No matching")
    }


def extract(obj, key, n):
    if not valid(obj, key, n):
        return {}
    values = []
    for box in (obj, obj.get("tickets"), obj.get("members")):
        if not isinstance(box, dict) or key not in box:
            continue
        if not valid(box, key, n) or not valid(box[key], key, n):
            return {}
        values.append(box[key])
    if not values or any(x != values[0] for x in values):
        return {}
    return values[0]


def unwrap(s):
    try:
        v = json.loads(s, object_pairs_hook=unique)
    except (ValueError, RecursionError):
        return s
    if (
        isinstance(v, dict)
        and type(v.get("status")) is int
        and isinstance(v.get("output"), str)
    ):
        return v["output"]
    return s


def answers(targets, raw, n, events):
    try:
        obj = json.loads(raw, object_pairs_hook=unique)
    except (ValueError, RecursionError):
        obj = {}
    got = evidence(events)
    marks = {}
    for k, t in targets.items():
        key = t.get("ticket", k)
        x = extract(obj, key, n)

        def compare(p, v):
            if isinstance(v, dict):
                return all(compare(p + "." + a, z) for a, z in v.items())
            leaf = x
            for a in p.split("."):
                leaf = leaf.get(a) if isinstance(leaf, dict) else None
            return norm(leaf) == norm(v)

        marks[k] = {p: compare(p, v) for p, v in t["facts"].items()}
        if "verify" in t:
            marks[k]["verified"] = got.get(key) == t["verify"]
    return marks


def visible(leaves, payload, events, cache):
    lookup = {
        e["result"].get("receipt"): e["args"].get("ticket_id")
        for e in events
        if e["tool"] == b.L.VERIFY and e["result"].get("observation")
    }
    hits = {}
    for i, msg in enumerate(payload["messages"]):
        if msg["role"] != "user":
            continue
        blocks = msg["content"]
        if isinstance(blocks, str):
            blocks = [dict(type="text", text=blocks)]
        for j, block in enumerate(blocks):
            kind = block.get("type")
            if kind == "tool_result":
                s = block["content"]
                if isinstance(s, list):
                    s = "\n".join(x.get("text", "") for x in s)
                s = unwrap(s)
            elif kind == "text":
                s = block.get("text", "")
                if (
                    "continued from a previous conversation" not in s
                    and "live_testimony" not in s
                ):
                    continue
            else:
                continue
            tag = (kind, s)
            if tag not in cache:
                found = {}
                lines = set(z.strip() for z in s.splitlines())
                short = norm(s)
                for key, leaf in leaves.items():
                    body = leaf["body"]
                    if leaf.get("ticket"):
                        ok = any(
                            t == leaf["ticket"]
                            and receipt
                            and receipt in s
                            and body in s
                            for receipt, t in lookup.items()
                        )
                    elif leaf.get("row"):
                        ok = body in lines
                    elif leaf.get("table"):
                        row = leaf["table"]
                        ok = any(
                            body == z
                            or str(tuple(row)) == z
                            or str(row) == z
                            or json.dumps(row) == z
                            or "\t".join(map(str, row)) == z
                            for z in lines
                        )
                    else:
                        ok = norm(body) in short and norm(leaf.get("also", "")) in short
                    if ok:
                        found[key] = kind
                cache[tag] = found
            for k, source in cache[tag].items():
                hits.setdefault(k, [source, i, j])
    return hits
