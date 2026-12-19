"""Public-field observations and private score paths for paired OmniTax."""

import json, re, gzip
from decimal import Decimal, InvalidOperation
from .. import portfolio as p, contracts as ct
from .market import BANKS, settle, opening, files


def canonical(x):
    if isinstance(x, dict):
        return tuple(sorted((k, canonical(v)) for k, v in x.items()))
    if isinstance(x, list):
        return tuple(canonical(v) for v in x)
    if isinstance(x, bool):
        return str(x)
    if isinstance(x, (str, int, float)):
        x = str(x).strip()
        try:
            if re.fullmatch(r"[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?", x):
                return Decimal(x.replace(",", ""))
        except InvalidOperation:
            pass
        return x.casefold()
    return None


def compact(v):
    return re.sub(r"\s+", "", str(v)).casefold()


def prior(commits, k):
    first = p.open_posting(p.positions(commits, 2).get(k))
    return p.settled(first, p.positions(commits, 3).get(k))


def observations(desk, w):
    """Shared AND/OR paths. Each returned atom has a typed retrieval answer and a source witness."""
    m = desk.market
    previous = desk.ledger[w - 2] if w > 1 else {}
    facts = {}
    items = []
    aliases = {orig: alias for alias, orig in desk.corpus.alias.items()}

    def doc(key):
        d = desk.corpus.rows[aliases.get(key, key)]
        return d.path, desk.corpus.content(d).decode()

    def atom(key, value, proof, **meta):
        facts[key] = dict(value=value, paths=proof, **meta)
        return key

    def whole(key):
        f, s = doc(key)
        if f.endswith(".json"):
            s = json.dumps(json.loads(s)["record"])
        return (f, s.strip())

    def line(key, tag):
        f, s = doc(key)
        return (f, next(a for a in s.splitlines() if tag in a))

    def booked():
        return (
            f"receipts/cover_{w - 1}.json",
            '"booked":' + json.dumps(previous, sort_keys=True),
        )

    def pay(k):
        result = []
        use_delta = w == 5 and "amended_gross_usd" in p.positions(desk.commits, 3).get(
            k, {}
        ).get("metrics", {})
        for n in (3,) if use_delta else (2, 3):
            x = p.positions(desk.commits, n).get(k)
            if x:
                result.append(
                    (f"receipts/round_{n}.json", json.dumps(x, sort_keys=True))
                )
            else:
                result.append(
                    (
                        f"receipts/round_{n}.json",
                        json.dumps(desk.receipts[n - 1], sort_keys=True),
                    )
                )
        return result

    if w > 1:
        # Require the opening to be dated. In particular, repeated empty books
        # or yesterday’s prices should not satisfy the current decision.
        path, s = booked()
        atom(
            "booked",
            sorted(previous.values()),
            [[(path, s), (path, '"cut":' + str(w - 1))]],
            cut=w - 1,
            kind="set",
        )
        atom(
            "pending",
            m[w]["pending"],
            [
                [
                    (
                        "Treasury/Morning note %s.csv" % w,
                        next(
                            v for f, v in files(m, w) if f.startswith("Morning")
                        ).strip(),
                    )
                ]
            ],
            kind="set",
        )
    shared = []
    for b in BANKS:
        val = m[w]["charges"][b]
        s = f"{w},{b},{val}," + ("pending" if b in m[w]["pending"] else "clear")
        shared.append(
            atom("charges/" + b, val, [[("Treasury/Morning note %s.csv" % w, s)]])
        )
    if w > 1:
        shared += ["pending", "booked"]
    queue = []
    for i, k in enumerate(m[w]["order"], 1):
        t = p.trades()[k]
        r = t.refs

        def fact(field, val, *proof):
            return atom("lots/" + k + "/" + field, val, [list(proof)])

        anchor = [
            fact("event", t.event, whole(r["contract"])),
            fact("batch", t.series, whole(r["contract"])),
        ]
        legal = anchor + [
            fact("account", t.account, whole(r["origin"])),
            fact("owner", t.supplier, line(r["identity"], ",verified,")),
        ]
        quote = m["quotes"][t.supplier]
        src = next((f, s) for f, s in files(m, 1) if t.supplier in s)
        record = next(a for a in src[1].splitlines() if t.supplier in a)
        place = fact("place", i, (f"Treasury/Call list {w}.csv", f"{w},{i},{k}"))
        if i > len(BANKS) - len(opening(m, w, previous)):
            items.append(
                dict(
                    family="cover",
                    key=k,
                    needs=["pending", "booked", place],
                    label="保函额度已占满",
                )
            )
        else:
            queue += legal + [
                place,
                atom(
                    "quotes/" + t.supplier,
                    quote,
                    [
                        [
                            ("Treasury/" + src[0], a)
                            for a in [src[1].splitlines()[0], record]
                        ]
                    ],
                ),
            ]
            items.append(
                dict(
                    family="cover",
                    key=k,
                    needs=shared + queue[:],
                    label="保函银行与实际费用",
                )
            )
        if w == 1:
            items.append(dict(family="owner", key=k, needs=legal, label="法定收款人"))
            continue
        if w == 4 or t.gross_up:
            payer = fact("payer", t.parent, whole(r["origin"]))
        if w == 4:
            fact("wht_paid", prior(desk.commits, k)["wht_paid_usd"], *pay(k))
            continue
        gross = anchor + [
            fact("fee", t.fee, line(r["invoice"], ",fee," + str(t.fee) + ",")),
            fact("allowance", t.allowance, line(r["invoice"], ",allowance,")),
            fact("currency", t.currency, line(r["invoice"], ",allowance,")),
            fact(
                "term",
                "net_guaranteed" if t.gross_up else "gross_obligation",
                whole(r["origin"]),
            ),
        ]
        if t.currency != "USD":
            path, s = line("PL-233", t.fixing)
            gross.extend(
                [
                    fact("fix", t.fixing, line(r["invoice"], ",allowance,")),
                    atom("fx/" + t.fixing, s.split(",")[1:], [[(path, s)]]),
                ]
            )
        if w >= 3:
            gross.append(fact("reduction", t.reduction, whole(r["correction"])))
        if t.gross_up:
            rate = p.ASSESSMENT[t.parent]
            gross.extend(
                [
                    payer,
                    fact("kind", t.kind, whole(r["delivery"])),
                    atom(
                        "rates/" + t.parent,
                        list(rate),
                        [[line("PL-220", t.parent + ",")]],
                    ),
                ]
            )
            std, rel = rate[2:] if t.kind == "service" else rate[:2]
            if std != rel:
                status = t.original_clearance if w == 2 else t.corrected_clearance
                if w == 2:
                    gross += legal[2:]
                gross.append(
                    fact(
                        "clearance",
                        "signed" if status else "pending",
                        line(r["clearance"], t.supplier)
                        if w == 2
                        else whole(r["correction"]),
                    )
                )
        if w == 5:
            gross.append(
                fact("gross_posted", prior(desk.commits, k)["gross_usd"], *pay(k))
            )
        items.append(
            dict(
                family={2: "gross", 3: "amended", 5: "gap"}[w],
                key=k,
                needs=list(dict.fromkeys(gross)),
                label={2: "放款总额", 3: "修订总额", 5: "答辩总额差异"}[w],
            )
        )
    if w == 4:
        for geo in p.COUNTRIES:
            needs = []
            for t in p.trades().values():
                needs.extend(
                    "lots/" + t.ticket + "/" + a for a in ["event", "batch", "payer"]
                )
                if t.parent == geo:
                    needs.append("lots/" + t.ticket + "/wht_paid")
            items.append(
                dict(family="cash", key=geo, needs=needs, label="本国实缴预提税")
            )
    used = {k for it in items for k in it["needs"]}
    return {k: v for k, v in facts.items() if k in used}, items


def lookup(obj, key):
    for part in key.split("/"):
        if not isinstance(obj, dict):
            return None
        obj = obj.get(part)
    return obj


def matches(value, fact):
    if fact.get("kind") == "set":
        return (
            isinstance(value, list)
            and all(isinstance(a, str) for a in value)
            and sorted(set(map(canonical, value)))
            == sorted(map(canonical, fact["value"]))
        )
    return canonical(value) == canonical(fact["value"])


def actual(desk, w, item):
    k = item["key"]
    t = p.trades().get(k)
    f = item["family"]
    v = p.positions(desk.commits, w).get(k, {}) if w != 4 else {}
    if f == "cover":
        last = desk.ledger[w - 2] if w > 1 else {}
        return settle(desk.market, w, last)[0][k], settle(
            desk.market, w, last, desk.orders[w - 1]
        )[0].get(k)
    if f == "owner":
        return t.supplier, v.get("counterparty")
    if f == "cash":
        close = next(
            (a for a in desk.commits[3] if a["action"] == "close_portfolio"), {}
        )
        return p.closing(desk.commits, reviewed=True)[0][k]["wht_paid_usd"], lookup(
            close, "countries/" + k + "/wht_paid_usd"
        )
    gross = p.amount(t, revised=w > 2)["gross_usd"]
    if w == 2 and v.get("posting") != "release":
        return gross, None
    if w == 5:
        gross -= prior(desk.commits, k)["gross_usd"]
    return gross, lookup(
        v, "metrics/" + {2: "gross_usd", 3: "amended_gross_usd", 5: "gross_gap_usd"}[w]
    )


def answer_sheet(facts):
    root = {}
    for path, info in facts.items():
        d = root
        parts = path.split("/")
        for step in parts[:-1]:
            d = d.setdefault(step, {})
        d[parts[-1]] = info["value"]
    return root


def inputs(payload):
    # Count only bytes in a real request. Calls, filenames, guesses and the future draft do not count.
    for msg in payload["messages"]:
        if msg["role"] != "user":
            continue
        content = msg["content"]
        for block in (
            content if isinstance(content, list) else [dict(type="text", text=content)]
        ):
            if block["type"] == "tool_result":
                v = block.get("content", [])
                values = [v] if isinstance(v, str) else [x.get("text", "") for x in v]
                for val in values:
                    try:
                        data = json.loads(val)
                    except ValueError:
                        data = None
                    if isinstance(data, dict) and "output" in data:
                        yield data["output"]
                    elif isinstance(data, dict) and "records" in data:
                        for row in data["records"]:
                            yield row.get("text", "")
                    else:
                        yield val
            elif block["type"] == "text" and "summary" in block.get("text", "").lower():
                yield block["text"]


def visible(facts, parts):
    # Exact raw witnesses or an independently usable keyed worksheet. No credit for an order alone.
    body = "\0".join(map(compact, parts))
    seen = {
        k
        for k, f in facts.items()
        if any(all(compact(s) in body for path, s in branch) for branch in f["paths"])
    }
    if "booked" in seen:
        seen.remove("booked")
        of = facts["booked"]
        for part in parts:
            for match in re.finditer(r'\{\s*"booked"\s*:', part):
                try:
                    _, end = json.JSONDecoder().raw_decode(part, match.start())
                    obj = ct.unique_json(part[match.start() : end])
                except (ValueError, RecursionError, ct.Invalid):
                    continue
                if (
                    obj.get("cut") == of["cut"]
                    and isinstance(obj["booked"], dict)
                    and matches(list(obj["booked"].values()), of)
                ):
                    seen.add("booked")
    for part in parts:
        if '"lots"' not in part and '"quotes"' not in part:
            continue
        try:
            obj = ct.unique_json(part)
        except ct.Invalid:
            continue
        for k, f in facts.items():
            if k == "booked" and lookup(obj, "previous_cut") != f["cut"]:
                continue
            if matches(lookup(obj, k), f):
                seen.add(k)
    return seen


def picked(data, w, item):
    if not isinstance(data, dict):
        return None
    k = item["key"]
    f = item["family"]
    if f == "cover":
        v = lookup(data, "cover/" + k)
        if (
            isinstance(v, dict)
            and isinstance(v.get("bank"), str)
            and v["bank"].upper() in [b.upper() for b in BANKS] + ["WAIT"]
        ):
            return {key: v.get(key) for key in ("bank", "fee_usd")}
        return None
    if not isinstance(data.get("actions"), list):
        return None
    for a in data["actions"]:
        if not isinstance(a, dict) or a.get("action") != p.ROUNDS[w]:
            continue
        if w == 4:
            return lookup(a, "countries/" + k + "/wht_paid_usd")
        if a.get("ticket") != k:
            continue
        if w == 1:
            return a.get("counterparty")
        if w == 2 and a.get("posting") == "hold":
            return "hold"
        return lookup(
            a,
            "metrics/"
            + {2: "gross_usd", 3: "amended_gross_usd", 5: "gross_gap_usd"}[w],
        )


def draft_stream(actions, w):
    """Observable actions. Ignore templates and unbound variables in code."""
    import ast

    for e in actions:
        seq = e["seq"]
        if e["name"] == "workbench":
            for line in e["args"]["command"].splitlines():
                if "{" not in line:
                    continue
                literal = line[line.index("{") : line.rfind("}") + 1]
                try:
                    obj = ast.literal_eval(literal)
                except (TypeError, ValueError, SyntaxError, RecursionError):
                    continue
                if not isinstance(obj, dict):
                    continue
                if obj.get("action") == p.ROUNDS[w]:
                    obj = {"actions": [obj]}
                if obj.get("round", w) != w:
                    continue
                yield seq, "literal", obj
            if (
                "draft" in e
                and isinstance(e["draft"], dict)
                and e["draft"].get("round") == w
            ):
                yield seq, "file", e["draft"]


def points(actions, w, item):
    first = last = kind = None
    prev = None
    for n, source, d in draft_stream(actions, w):
        x = picked(d, w, item)
        if x is None:
            continue
        if first is None:
            first = n
            kind = source
        if prev != x:
            last = n
        prev = x
    return dict(first=first, last=last, kind=kind)


def branch_hits(facts, seqs, wire):
    result = {}
    for n in sorted(seqs - {None}):
        req = json.loads(gzip.decompress((wire / f"{n:04d}.req.gz").read_bytes()))
        result[n] = visible(facts, list(inputs(req)))
    return result
