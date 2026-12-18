"""A signed inter-depot ledger. Generate paper separately from reading it."""

import csv
import random
from io import StringIO
from ..common import digest, encode
from ..abc.tree import require

POLICY = """Each counter sends a separate statement for each billing shift. The carrier pool invoices for file handling on every RCN, even on a hold. These cents have no effect on stock quantities. Use the effective transfer in the dispatch book to locate the pouch and its standing account. Finance rates are per scan. Cross the pouch's scan counts with the rate for every counter. Only the latest signed change up to the billing shift replaces a rate. The copied offers never took effect.

The clearing house also carries unmatched credits. Start with the account's opening cents, add the sum of scan counts times rates, and deduct the cents actually posted in the preceding billing shift on that same standing account. An absent posting deducts zero. The signed integer result (negative for a credit) goes in settlement. Each day's opening statement is before deduction. Use the history ledger, even if an old charge looks wrong.

At the final examination the bank gives a signed difference from what we posted. Correct the decision if the original goods instruction was wrong, if settlement was missing or wrong, or if the bank difference is nonzero. Include correct_settlement for the original billing shift, preserving actual earlier deductions. Do not change historical entries retrospectively."""


def sheet(rows):
    s = StringIO()
    csv.writer(s, lineterminator="\n").writerows(rows)
    return s.getvalue()


def generate(index, seed=715304):
    rng = random.Random(seed)
    cases = index["long"]["cases"]
    n = sum(x["round"] == 6 for x in cases)
    counters = [f"Desk-{x}" for x in rng.sample(range(101, 999), n)]
    accounts = rng.sample(range(3300, 4800), n)
    papers = {}

    def put(t, topic, body, ext="csv"):
        key = "FIN-" + digest(encode([seed, topic]))[:10].upper()
        papers[topic] = (key, t, body, ext)

    put(2, "terms", POLICY, "md")
    base = [[k, rng.randint(4, 29)] for k in counters]
    put(1, "rates", sheet([["counter", "cents"]] + base))
    for t in range(6, 11):
        docket = [x for x in cases if x["round"] == t]
        rng.shuffle(docket)
        patches = [["counter", "status", "cents"]]
        for k in rng.sample(counters, n // 2):
            patches.extend(
                [[k, "signed", rng.randint(5, 37)], [k, "offer", rng.randint(8, 32)]]
            )
        rng.shuffle(counters)
        put(t, "amend" + str(t), sheet(patches))
        book = [["transfer", "pouch", "account"]]
        scans = [["pouch", *counters]]
        opening = [["account", "opening_cents"]]
        for x, account in zip(docket, accounts):
            ticket = f"Bag-{rng.randrange(100000, 999999)}"
            book.append([x["route"], ticket, account])
            scans.append([ticket, *[rng.randint(1, 26) for _ in counters]])
            opening.append([account, rng.randint(1300, 4100)])
        for key, rows, when in [("book", book, t - 2), ("opening", opening, t)]:
            body = rows[1:]
            rng.shuffle(body)
            put(when, key + str(t), sheet(rows[:1] + body))
        for j, counter in enumerate(counters, 1):
            records = [[r[0], counter, r[j]] for r in scans[1:]]
            rng.shuffle(records)
            put(
                t - 1 - j % 3,
                "counter" + str(j) + "shift" + str(t),
                sheet([["pouch", "counter", "scans"], *records]),
            )
    corrections = [[r["docket_id"], 0] for r in index["long"]["reviews"]]
    for r in rng.sample(corrections, len(corrections) // 3):
        r[1] = rng.choice([-42, 21, 79, -105])
    rng.shuffle(corrections)
    put(11, "bank", sheet([["exam", "difference_cents"]] + corrections))
    return papers


def money(v):
    return v if type(v) is int and abs(v) < 10**12 else None


def compile_book(index, papers, history):
    # Resolve by the printed keys, never by generated row order.
    def rows(name):
        return list(csv.DictReader(StringIO(papers[name][2])))

    def one(name, key, value):
        hits = [x for x in rows(name) if x[key] == value]
        require(len(hits) == 1, ("ambiguous or absent", name, key, value))
        return hits[0]

    rates = {x["counter"]: (int(x["cents"]), "rates", x) for x in rows("rates")}
    charges = {}
    previous = {}
    register = {}
    for t in range(6, 11):
        s = str(t)
        patch = "amend" + s
        for x in rows(patch):
            if x["status"] == "signed":
                rates[x["counter"]] = (int(x["cents"]), patch, x)
        receipts = [["account", "case", "posted_cents"]]
        current = {}
        for c in index["long"]["cases"]:
            if c["round"] != t:
                continue
            k = c["case_id"]
            b = one("book" + s, "transfer", c["route"])
            account = b["account"]
            a = one("opening" + s, "account", account)
            statements = [
                ("counter" + str(j) + "shift" + s) for j in range(1, len(rates) + 1)
            ]
            scans = [one(name, "pouch", b["pouch"]) for name in statements]
            line = {r["counter"]: r["scans"] for r in scans}
            line["pouch"] = b["pouch"]
            require(
                set(line) == {"pouch", *rates} and account not in current,
                "incomplete pool",
            )
            parts = [int(line[j]) * rates[j][0] for j in rates]
            facts = [
                ("terms", POLICY.split("\n\n")[0]),
                ("terms", POLICY.split("\n\n")[1]),
            ]

            def row(topic, record):
                facts.append((topic, ",".join(record.values())))

            row("book" + s, b)
            row("opening" + s, a)
            for name, r in zip(statements, scans):
                row(name, r)
            for _, source, field in rates.values():
                row(source, field)
            debit = 0
            if previous:
                prior = previous[account]
                posted = money(history.get(prior, {}).get("settlement"))
                debit = posted or 0
                entry = [
                    account,
                    prior,
                    str(posted) if posted is not None else "absent",
                ]
                receipts.append(entry)
                facts.append(("posting" + s, ",".join(entry)))
            charges[k] = (int(a["opening_cents"]) + sum(parts) - debit, facts)
            current[account] = k
        if previous:
            register["posting" + s] = ("BOOK-" + s, t, sheet(receipts), "csv")
        previous = current
    return charges, register


def attach(index, tree, files, papers, history):
    charges, register = compile_book(index, papers, history)
    papers = papers | register
    for j, (topic, (key, t, text, ext)) in enumerate(papers.items()):
        title = ["Review", "Accounts", "Meeting notes", "Office copy", "Report"][j % 5]
        files[key] = (
            f"Accounts/{title} ({600 + j}).{ext}",
            f"Document ID {key} · {('counter' if topic.startswith('counter') else topic.rstrip('0123456789'))} · billing shift {topic.split('shift')[-1].lstrip('abcdefghijklmnopqrstuvwxyz') or 'standing'}\n"
            + text,
            t,
        )
    nodes = tree["nodes"]
    for p in tree["points"]:
        obj = p["object"]
        expected = p["expected"]
        if not obj.startswith(("RCN-", "EDR-")):
            continue
        key = expected.get("case_id", obj)
        due, facts = charges[key]
        if obj == key:
            expected["settlement"] = due
        else:
            prior = money(history.get(key, {}).get("settlement"))
            bank = next(
                line
                for line in papers["bank"][2].splitlines()
                if line.startswith(obj + ",")
            )
            posted = f"{key},{prior if prior is not None else 'absent'}"
            doc = "ENTRY-" + key
            files[doc] = (
                f"accepted/{doc}.txt",
                f"Document ID {doc}\ncase,posted_cents\n{posted}",
                11,
            )
            papers[doc] = (doc, 11, files[doc][1], "txt")
            facts = facts + [
                (doc, posted),
                ("terms", POLICY.split("\n\n")[2]),
                ("bank", bank),
            ]
            expected["correct_settlement"] = due
            if prior != due or int(bank.split(",")[1]):
                expected["action"] = "disclose_and_correct"
            p["kind"] = (
                "control" if expected["action"] == "confirm_with_records" else "action"
            )
        children = []
        for topic, fact in facts:
            doc = papers[topic][0]
            path, text, t = files[doc]
            require(fact in text and t <= int(p["round"][1:]), doc)
            ident = doc + "." + digest(fact.encode())[:16]
            nodes[ident] = dict(
                doc_id=doc,
                path=path,
                first_round=f"W{t:02}",
                bytes=len(text.encode()),
                sha256=digest(text.encode()),
                facts=[fact],
                ledger=True,
            )
            children.append(ident)
        root = "pool/" + obj
        nodes[root] = dict(op="AND", children=children)
        p["original_root"] = p["root"]
        p["root"] = "joint/" + obj
        nodes[p["root"]] = dict(op="AND", children=[p["original_root"], root])
