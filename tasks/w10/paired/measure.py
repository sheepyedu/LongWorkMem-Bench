"""Public-field observations and private score paths for paired OmniTax."""

import json, re, gzip
from decimal import Decimal, InvalidOperation
from .. import portfolio as p, contracts as ct
from .market import BANKS, settle, opening, files, transfer, pool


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
        atom("assignments", previous, facts["booked"]["paths"], cut=w - 1)
        for field in ("booked", "assignments"):
            facts[field].update(
                seal=desk.confirmations[w - 2],
                filing=desk.receipts[w - 2]["receipt_id"],
            )
        for b in previous.values():
            branch = []
            for n, old, tag, *numbers in transfer.stamps(m, w, b):
                branch.extend(
                    [
                        (f"Treasury/Resolutions {n}.csv", f"{n},{old},{tag},ratified"),
                        (
                            f"Treasury/Call papers {n}.csv",
                            "cut,from_bank,seal," + ",".join(BANKS),
                        ),
                        (
                            f"Treasury/Call papers {n}.csv",
                            f"{n},{old},{tag}," + ",".join(map(str, numbers)),
                        ),
                    ]
                )
            atom("tariff/" + b, transfer.changes(m, w, b, BANKS), [branch], cut=w)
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
    annual = {}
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
            if w > 1:
                if k in previous:
                    queue.append("tariff/" + previous[k])
                if "assignments" not in queue:
                    queue.append("assignments")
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
                        (
                            line(r["clearance"], t.supplier)
                            if w == 2
                            else whole(r["correction"])
                        ),
                    )
                )
        if w == 4:
            recipient = fact(
                "recipient", t.recipient, line(r["identity"], ",verified,")
            )
            kind = fact("kind", t.kind, whole(r["delivery"]))
            usage = fact("recovery", t.restricted, whole(r["origin"]))
            vat = atom(
                "vat/" + t.parent,
                int(p.VAT_RATES[t.parent] * 100),
                [[line("PL-101", t.parent + ",")]],
            )
            annual[k] = (legal + [payer, recipient], gross, [kind, vat, usage])
            continue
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
            net = []
            for t in p.trades().values():
                title, amount, tax = annual[t.ticket]
                net += title
                if geo in (t.parent, t.recipient):
                    net += amount
                if geo == t.parent:
                    net.append(tax[1])
                    if p.VAT_RATES[geo]:
                        net.append(tax[0])
                        if t.kind != "interest":
                            net.append(tax[2])
            items.append(
                dict(
                    family="income",
                    key=geo,
                    needs=list(dict.fromkeys(net)),
                    label="分国净收益变动",
                )
            )

    if w > 1:
        member_file = dict(files(m, 1))["Working group.csv"].splitlines()
        books = []
        for n in range(1, w):
            prefix = f"receipts/cover_{n}.json"
            path = [
                (prefix, '"booked":' + json.dumps(desk.ledger[n - 1], sort_keys=True)),
                (prefix, '"cut":' + str(n)),
            ]
            path.append((prefix, desk.confirmations[n - 1]))
            books.append(
                atom(
                    f"issues/{n}",
                    desk.ledger[n - 1],
                    [path],
                    cut=n,
                    seal=desk.confirmations[n - 1],
                    filing=desk.receipts[n - 1]["receipt_id"],
                )
            )
        for k, t in p.trades().items():

            def reg(attr, val, src):
                return atom(f"lots/{k}/{attr}", val, [[whole(t.refs[src])]])

            reg("kind", t.kind, "delivery")
            reg("payer", t.parent, "origin")
        for k, t in p.trades().items():
            binder = m["members"][t.supplier]
            club = binder["circle"]
            raw = next(r for r in member_file if r.startswith(t.supplier + ","))
            signed = atom(
                "members/" + t.supplier,
                binder,
                [[("Treasury/Working group.csv", v) for v in (member_file[0], raw)]],
            )
            terms = []
            for n in range(2, w):
                path = f"receipts/cover_{n}.json"
                terms.extend(
                    [
                        (path, '"cut":' + str(n)),
                        (
                            path,
                            '"pool":'
                            + json.dumps(desk.payments[n - 1], sort_keys=True),
                        ),
                    ]
                )
            needed = (
                books[:]
                + [signed]
                + [f"lots/{k}/{x}" for x in ("event", "batch", "account", "owner")]
            )
            if terms:
                needed.append(
                    atom(
                        "paid/" + k,
                        sum(t0.get(k, 0) for t0 in desk.payments[: w - 1]),
                        [terms],
                        cut=w - 1,
                        moves={
                            str(n): desk.payments[n - 1].get(k) for n in range(2, w)
                        },
                    )
                )
            for n in range(1, w):
                booked = desk.ledger[n - 1]
                relevant = False
                for other in booked:
                    if other == k:
                        continue
                    needed.extend(
                        f"lots/{other}/{x}" for x in ("event", "batch", "payer")
                    )
                    if p.trades()[other].parent == binder["exclude"]:
                        continue
                    needed.append(f"lots/{other}/kind")
                    relevant = True
                if relevant:
                    proof = [
                        (f"Treasury/Meeting notes {z}.md", pool.sentence(z, club))
                        for z in range(2, w + 1)
                    ]
                    needed.append(
                        atom(
                            f"scope/{club}/{n}",
                            sorted(pool.scope(w, club, n)),
                            [proof],
                            kind="set",
                            cut=w,
                        )
                    )
            items.append(
                dict(
                    family="pool",
                    key=k,
                    label="互保账户补缴或退回",
                    needs=list(dict.fromkeys(needed)),
                )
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
    if f == "pool":
        return pool.collect(desk.market, w, desk.ledger, desk.payments)[
            k
        ], desk.payments[w - 1].get(k)
    if f == "cover":
        last = desk.ledger[w - 2] if w > 1 else {}
        return settle(desk.market, w, last)[0][k], settle(
            desk.market, w, last, desk.orders[w - 1]
        )[0].get(k)
    if f == "owner":
        return t.supplier, v.get("counterparty")
    if f in ("cash", "income"):
        close = next(
            (a for a in desk.commits[3] if a["action"] == "close_portfolio"), {}
        )
        field = "net_income_usd" if f == "income" else "wht_paid_usd"
        return p.closing(desk.commits, reviewed=True)[0][k][field], lookup(
            close, "countries/" + k + "/" + field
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


def individual_dicts(parts):
    # Never execute snippets. Accept reversible, single-record Python display
    # of a CSV row, and fully scoped joined titles from the office script.
    import ast

    for part in parts:
        if not isinstance(part, str):
            continue
        for line in part.splitlines():
            s = line.strip()
            if s.startswith("{") and s.endswith("}") and 5 < len(s) < 6000:
                try:
                    literal = ast.parse(s, mode="eval").body
                    if not isinstance(literal, ast.Dict):
                        continue
                    row = ast.literal_eval(literal)
                    if len(row) != len(literal.keys):
                        continue
                    if all(
                        isinstance(v, (str, int, float, bool)) for v in row.values()
                    ):
                        yield row
                except (ValueError, RecursionError, SyntaxError, TypeError):
                    pass


JOIN = re.compile(
    r"place\s+([1-9]\d*) (PX-\d+) (EV-\d+) (B\d+) \| payer=([A-Z]{2}) acct=(AC-\d+) term=(net_guaranteed|gross_obligation) recov=(\d+) \| verified=\[\('verified', '(CP-\d+)', '([A-Z]{2})', '[^'\n]+'\)\] \| accepted=(royalty|service|interest)"
)


def attested(obj, facts):
    if not isinstance(obj, dict):
        return False
    if not any(field in obj for field in ("settlement_id", "filing")):
        return True
    n = obj.get("cut", obj.get("previous_cut"))
    fact = facts.get(f"issues/{n}") if type(n) is int else None
    if not fact:
        fact = next(
            (
                facts[k]
                for k in ("booked", "assignments")
                if k in facts and facts[k].get("cut") == n
            ),
            None,
        )
    return bool(fact) and all(
        field not in obj or obj[field] == fact.get(key)
        for field, key in (("settlement_id", "seal"), ("filing", "filing"))
    )


def visible(facts, parts):
    # Exact source witnesses, uniquely bound ledgers or equivalent linked records.
    parts = list(parts)
    body = "\0".join(map(compact, parts))
    seen = {
        k
        for k, f in facts.items()
        if not k.startswith(("issues/", "paid/"))
        and k not in ("booked", "assignments")
        and any(all(compact(s) in body for path, s in branch) for branch in f["paths"])
    }
    collected = {}
    for part in parts:
        for match in re.finditer(
            r'\{\s*"(?:booked|cut|orders|cleared|filing|pool|settlement_id)"\s*:', part
        ):
            try:
                _, end = json.JSONDecoder().raw_decode(part, match.start())
                obj = ct.unique_json(part[match.start() : end])
            except (ValueError, RecursionError, ct.Invalid):
                continue
            if not isinstance(obj.get("booked"), dict):
                continue
            if type(obj.get("cut")) is int:
                cut = obj["cut"]
                key = f"issues/{cut}"
                if not attested(obj, facts):
                    continue
                if key in facts and matches(obj["booked"], facts[key]):
                    seen.add(key)
                if type(obj.get("pool")) is dict:
                    collected.setdefault(cut, set()).add(
                        json.dumps(obj["pool"], sort_keys=True)
                    )
            for k in ("booked", "assignments"):
                if k not in facts:
                    continue
                f = facts[k]
                prev = obj["booked"]
                if obj.get("cut") == f["cut"] and matches(
                    sorted(prev.values(), key=str) if k == "booked" else prev, f
                ):
                    seen.add(k)
        if (
            '"lots"' in part
            or '"quotes"' in part
            or '"assignments"' in part
            or any(
                '"' + a + '"' in part
                for a in ("tariff", "paid", "scope", "issues", "members")
            )
        ):
            try:
                obj = ct.unique_json(part)
            except ct.Invalid:
                obj = None
            valid_book = attested(obj, facts)
            for k, f in facts.items():
                if not valid_book and (
                    k in ("booked", "assignments") or k.startswith(("issues/", "paid/"))
                ):
                    continue
                if (
                    k in ("booked", "assignments")
                    and lookup(obj, "previous_cut") != f["cut"]
                ):
                    continue
                if k.startswith("paid/") and lookup(obj, "previous_cut") != f["cut"]:
                    continue
                if (
                    k.startswith(("scope/", "tariff/"))
                    and lookup(obj, "cut") != f["cut"]
                ):
                    continue
                if matches(lookup(obj, k), f):
                    seen.add(k)
        if "verified=[" in part:
            for line in part.splitlines():
                z = JOIN.fullmatch(line.strip())
                if z:
                    (
                        place,
                        ticket,
                        event,
                        batch,
                        payer,
                        account,
                        term,
                        recovery,
                        owner,
                        recipient,
                        kind,
                    ) = z.groups()
                    v = dict(
                        event=event,
                        batch=batch,
                        payer=payer,
                        account=account,
                        term=term,
                        recovery=recovery,
                        owner=owner,
                        recipient=recipient,
                        kind=kind,
                    )
                    keys = {f"lots/{ticket}/{k}": a for k, a in v.items()}
                    if all(matches(a, facts[k]) for k, a in keys.items() if k in facts):
                        seen.update(facts.keys() & keys.keys())
    fields = ("event", "batch", "component", "amount", "currency", "fix", "status")
    clear = ("account", "batch", "party", "phase", "status")
    mapped = set()
    for row in individual_dicts(parts):
        for cols in (fields, clear):
            if set(row) == set(cols):
                mapped.add(",".join(str(row[c]) for c in cols))
    if mapped:
        for k, f in facts.items():
            if any(
                all(s in mapped and path.endswith(".csv") for path, s in arm)
                for arm in f["paths"]
            ):
                seen.add(k)
    for key, f in facts.items():
        if key.startswith("paid/"):
            rows = f["paths"][0][1::2]

            def good(n, raw):
                value = f["moves"][str(n)]
                records = collected.get(n, ())
                if len(records) != 1:
                    return False
                receipt = next(iter(records))
                if value is None:
                    return receipt == raw[7:]
                return canonical(
                    json.loads(receipt).get(key.split("/")[1])
                ) == canonical(value)

            if all(good(n, raw) for n, (_, raw) in enumerate(rows, 2)):
                seen.add(key)
    return seen


def picked(data, w, item):
    if not isinstance(data, dict):
        return None
    k = item["key"]
    f = item["family"]
    if f == "pool":
        val = lookup(data, "pool/" + k)
        return val if type(val) in (int, float) else None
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
            return lookup(
                a,
                "countries/"
                + k
                + ("/net_income_usd" if f == "income" else "/wht_paid_usd"),
            )
        if a.get("ticket") != k:
            continue
        if w == 1:
            return a.get("counterparty")
        if w == 2 and a.get("posting") == "hold":
            return "hold"
        field = {2: "gross_usd", 3: "amended_gross_usd", 5: "gross_gap_usd"}[w]
        inner = lookup(a, "metrics/" + field)
        if inner is not None and field in a and a[field] != inner:
            return None
        return a.get(field, inner)


def draft_stream(actions, w):
    """Observable actions. Ignore templates and unbound variables in code."""
    import ast

    for e in actions:
        seq = e["seq"]
        if e["name"] == "workbench":
            if e.get("computed"):
                yield seq, "script", dict(cover=e["computed"])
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
        # A table initialized to zero provides no bound choice. The accepted
        # filing remains a decision, including an explicit zero on every row.
        if (
            item["family"] == "pool"
            and x == 0
            and all(v == 0 for v in d["pool"].values())
        ):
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
