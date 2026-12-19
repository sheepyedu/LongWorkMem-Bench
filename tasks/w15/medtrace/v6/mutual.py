"""Account-by-facility mutual guarantees. Use actual previous postings, including defaults."""

import csv
from io import StringIO
from random import Random
from ..common import digest
from ..abc.tree import require
from ..v5.clearing import sheet, money

RULE = """Mutual desk | minutes circulated after finance called back
We had another long discussion about whether these were freight fees. They aren't. Settlement still goes to the carrier as usual. Every account separately posts a signed bond in cents, even on a hold. Positive means pay in and negative means draw back. Don't add it to settlement.

There are twelve facilities. Each is backed by one standing account. For an account, look up its own term with EACH facility, including its own. A signed rider replaces that pair's terms from the named shift onward until replaced. Offers and unsigned notes have no effect. The rider replaces both rates. Multiply units by the applicable rate in cents. Use the watch rate if that facility is on watch, otherwise the ordinary rate. Sum the twelve contributions as exposure. Post bond = exposure minus this shift's cash deposit minus the signed bond actually posted for that same account in the immediately preceding billing shift. The last two together are the effective escrow. A draw is negative. At W06, or if there was no usable preceding posting, the carry is zero.

For W06 the watch list depends on the original shift's accepted lot action against each facility's pledged batch. Only release_clean_supply is clear. For later shifts a facility is on watch if its backing account posted positive bond in the immediately preceding billing shift, or failed to post a usable integer. Zero and negative clear it. Use the signed close register, even when it records a mistake. Don't rebuild an ideal past.

At examination compare the bond actually posted with what was due then. An absent or incorrect bond also requires disclosure and correction. Always give correct_bond using the actual preceding close. This is independent of the bank discrepancy."""
NAMES = [
    "Elm",
    "Valley",
    "Pine",
    "Bay",
    "Vale",
    "Old Mill",
    "Ferry",
    "Quarry",
    "Park",
    "Abbey",
    "Union",
    "Grove",
]
BATCHES = [f"LOT-{x:02}" for x in (2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 14, 15)]


def rows(text):
    return list(csv.DictReader(StringIO(text)))


def papers(fin, seed=6839):
    rng = Random(seed)
    host = sorted(r["account"] for r in rows(fin["book6"][2]))
    rng.shuffle(host)
    names = NAMES[:]
    rng.shuffle(names)
    out = {}

    def put(key, t, path, text):
        out[key] = (f"Mutual/{path}", text, t)

    put("terms", 3, "Meeting follow-up.md", RULE)
    put(
        "partners",
        4,
        "Register.csv",
        sheet([["facility", "backer", "pledge"], *zip(names, host, BATCHES)]),
    )
    for j, name in enumerate(names):
        terms = [["facility", "account", "units", "ordinary", "watch"]]
        order = host[:]
        rng.shuffle(order)
        for acct in order:
            ordinary = rng.randint(3, 14)
            terms.append(
                [
                    name,
                    acct,
                    rng.randint(2, 17),
                    ordinary,
                    ordinary + rng.randint(4, 17),
                ]
            )
        put("base" + str(j), 1 + j % 5, f"Annex {name}.csv", sheet(terms))
    for t in range(6, 11):
        riders = [["effective", "account", "facility", "status", "ordinary", "watch"]]
        for acct in host:
            for j, name in enumerate(rng.sample(names, 4)):
                v = rng.randint(3, 14)
                riders.append(
                    [
                        t,
                        acct,
                        name,
                        "signed" if j != 2 else "offer",
                        v,
                        v + rng.randint(4, 16),
                    ]
                )
        escrow = [["shift", "account", "deposit"]] + [
            [t, k, rng.randint(1200, 2200)] for k in host
        ]
        put("rider" + str(t), t, f"Revised minutes {t}.csv", sheet(riders))
        put("fund" + str(t), t, f"Cash report {t}.csv", sheet(escrow))
    return out


def compute(fin, sheets, history):
    directory = rows(sheets["partners"][1])
    terms = {}
    rates = {}

    def orig(key):
        return rows(sheets[key][1])

    def line(r):
        return ",".join(r.values())

    for i in range(len(directory)):
        key = "base" + str(i)
        for r in orig(key):
            pair = r["account"], r["facility"]
            require(pair not in terms, "duplicate agreement")
            terms[pair] = (key, r)
            rates[pair] = (key, r)
    accounts = {r["backer"] for r in directory}
    require(
        len(directory) == len(accounts) == len({r["facility"] for r in directory}) == 12
        and len(terms) == 144,
        "portfolio",
    )
    charges = {}
    prev = {}
    for t in range(6, 11):
        s = str(t)
        book = rows(fin["book" + s][2])
        require(
            len(book) == 12 and {r["account"] for r in book} == accounts,
            "missing booking",
        )
        key = "rider" + s
        updates = set()
        for r in orig(key):
            if r["status"] == "signed":
                pair = r["account"], r["facility"]
                require(
                    pair in terms and int(r["effective"]) == t and pair not in updates,
                    "rider",
                )
                updates.add(pair)
                rates[pair] = (key, r)
        watch = {}
        posted = [["backer", "reference", "accepted"]]
        for partner in directory:
            a = partner["backer"]
            ref = partner["pledge"] if t == 6 else prev[a]
            val = history.get(ref, {}).get("action" if t == 6 else "bond")
            watch[a] = (
                (val != "release_clean_supply")
                if t == 6
                else (money(val) is None or val > 0)
            )
            posted.append([a, ref, "absent" if val is None else val])
        sheets["close" + s] = (f"Mutual/Statement {t}.csv", sheet(posted), t)
        funds = orig("fund" + s)
        require(len(funds) == 12 and {r["account"] for r in funds} == accounts, "funds")
        for fund in funds:
            a = fund["account"]
            e = 0
            docs = [
                ("terms", RULE),
                ("fund" + s, line(fund)),
                ("close" + s, sheets["close" + s][1].strip()),
                ("partners", sheets["partners"][1].strip()),
            ]
            for peer in directory:
                pair = a, peer["facility"]
                origin, contract = terms[pair]
                active, rate = rates[pair]
                e += int(contract["units"]) * int(
                    rate["watch" if watch[peer["backer"]] else "ordinary"]
                )
                docs.append((origin, line(contract)))
                if origin != active:
                    docs.append((active, line(rate)))
            carry = 0 if t == 6 else money(history.get(prev[a], {}).get("bond")) or 0
            charges[t, a] = (e, int(fund["deposit"]) + carry, docs)
        prev = {r["account"]: r["transfer"] for r in book}
        prev = {k: history.get("_routes", {}).get(v, v) for k, v in prev.items()}
    return charges


def bind(index, fin, history):
    return {
        **history,
        "_routes": {c["route"]: c["case_id"] for c in index["long"]["cases"]},
    }


def add(files, nodes, key, path, text, t, fact):
    require(fact in text, path)
    doc = "MUT-" + digest(key.encode())[:10].upper()
    entry = (path, text, t)
    require(files.setdefault(doc, entry) == entry, doc)
    ref = doc + "." + digest(fact.encode())[:16]
    nodes[ref] = dict(
        doc_id=doc,
        path=path,
        bytes=len(text.encode()),
        sha256=digest(text.encode()),
        first_round=f"W{t:02}",
        facts=[fact],
        mutual=True,
    )
    return ref
