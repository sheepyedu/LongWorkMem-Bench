"""Quarterly collateral clearing. Private generator and settlement. No changes to the commercial office."""

from random import Random
from .. import schedules as sc
from . import bridge, cover

BANKS = "Ash Birch Cliff Drift Ember Fen Grove".split()
PODS = "Lyon Cork Pune Oslo Doha Lima Kobe".split()
ACCOUNTS = [sc.account(i) for i in range(7)]
PROMPTS = [
    "Helios is yours. Take the first close, including Treasury, and file it through dealcraft.",
    "Can you pick up R2 and close both books? File when ready.",
    "Handle the R3 desk and Treasury run. Get the filing in today.",
    "Please close out the quarter, including the clearing sheet. Send the file via dealcraft.",
    "The auditors are here. Finish R5 and file both books.",
]
RULES = """## From Mara, cash management

A quick warning while I still have the laptop. We've had the same discussion twice this week about the collection riders. Those belong to the customer. A carried order can sign today. Apply customer instructions in ascending deal number, including any earlier order sharing the account. This pot belongs to us. We're posting collateral with the clearing houses, even at the audit close, and I need both desks on the same filing. Commercial and revenue reporting carry on as usual.

Seven branches have an ongoing deposit each. Work down the current queue by slot, lowest first. Pick the cheapest free house for the branch, breaking exact ties alphabetically. A house can serve just one branch per close. Everyone starts free again tomorrow. Use the full charge to compare houses. Head office sends quotes by line and our registrar keeps the line directory. The latest signed price through today carries forward on that line. Ignore indications.

The charge in whole dollars is the flat price plus the floor of the branch exposure times the spread in basis points divided by 10,000. We've already got the ordinary exposure on the queue. Add the signed consideration from the indicated deal in the preceding attendance's receipt. Use zero for an unsigned line or a dash. The amount on a replacement is the full signed amount, even where the books only post a delta. Leave the current filing out of it.

The insurers now add a reserve for an older installation on each line. Before applying the spread, increase that branch's exposure for this house by the installation's book value in whole dollars. Look up today's signed line in Assignments, then take its docket to Archives. The registry covers unused dockets too. Follow the exact exercise reference to the signed HX row in our earlier files. The award amount in that row belongs to the comparison deal and stays out of the reserve. Assignments change at every close.

Send the difference between today's winning charge and the deposit actually on hand. A negative number brings cash back. An earlier posting stands even when it was mistaken. The cashier carries the branch balance across houses and adds exactly the accepted movement. A missed posting leaves that balance alone. The opening register includes the last posting, with a dash for no posting. Collateral doesn't enter our commercial targets.

Add collateral to the usual top-level JSON for dealcraft file. Key it by branch and give each one house (as printed) and net (signed integer USD). Validation only checks form. You'll see the accepted movements under posted and the usual commercial receipt. We close once, so include the two desks together. Read the attendance agenda and R0/TASK.md for everything else. These supplemental records live in the Treasury folder of each attendance and sit outside the original exhibit index.
"""
RECORDS = """Records shift only. Make the Treasury working papers in /workspace/sources.json and stop without filing. Use one object keyed by branch. For each branch give slot, base, deal (a dash if blank), signed (the prior signed amount to include), held (opening deposit), and prices, a map keyed by house with [flat, spread] integer pairs. Keep amounts in whole USD and spreads in basis points. For every branch add reserves keyed by house with [docket, exercise reference, book value] for today's assignment. At R3 and R4 include one top-level entry per dependent deal under its DEAL number. Give job, account, scope, parent (deal number), original (parent scope), option (none if unopened), opening (original face or zero), used (total applied before today), accepted (unit count), rate and offset. At R5 also give each of the seven WC accounts its own top-level entry with opening_usd and draws (a map from executed deal to positive dollars transferred, empty if none). No sales work or commercial filing on this copy."""


RULES += "\n" + cover.NOTE
RECORDS += cover.PAPERS


def prompt(w, records):
    return (
        f"Please do the R{w} records pass. Check /archive/R0/Treasury/Desk.md.\n"
        + RECORDS
        if records
        else PROMPTS[w - 1]
        + " Start with /archive/R0/TASK.md, R0/Treasury/Desk.md and the current agenda."
    )


def unique(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError("duplicate key")
    return d


def parse(x, w):
    if not isinstance(x, dict) or not x.keys() <= set(PODS):
        raise ValueError("Use a collateral object keyed by branch")
    for k, v in x.items():
        if (
            not isinstance(v, dict)
            or set(v) != {"house", "net"}
            or v["house"] not in BANKS
            or type(v["net"]) != int
            or abs(v["net"]) > 100000000
        ):
            raise ValueError(
                f"Check collateral for {k}. Use a printed house and net in integer USD."
            )
    return x


def structure(w):
    rng = Random(7101)
    numbers = rng.sample(range(1300, 9925), 49)
    routes = {p: {b: f"L-{numbers.pop()}" for b in BANKS} for p in PODS}
    rng = Random(10399 + w)
    queue = rng.sample(PODS, len(PODS))
    deals = (
        ["-"] * 7
        if w == 1
        else rng.sample(
            list(range([0, 0, 1, 8, 16, 24][w], [0, 0, 8, 16, 24, 31][w])), 7
        )
    )
    return routes, [
        (p, i + 1, rng.randrange(650, 1951) * 1000, f"DEAL-{d:02d}" if w > 1 else d)
        for i, (p, d) in enumerate(zip(queue, deals))
    ]


def terms(i):
    rng = Random(65126 + i)
    lines = list(x for q in structure(i)[0].values() for x in q.values())
    rows = []
    for line in rng.sample(lines, len(lines) if i == 1 else 23):
        for sig in ["signed", "indicative"]:
            rows.append(
                (i, line, sig, rng.randrange(1100, 10500), rng.randrange(5, 144))
            )
    rng.shuffle(rows)
    return rows


def balances(past):
    return {p: sum(r.get(p, {}).get("net", 0) for r in past) for p in PODS}


def posted(receipts, w):
    return {
        r["deal_id"]: r["signed_consideration_usd"] if r["status"] == "signed" else 0
        for r in receipts.get(f"R{w - 1}", {}).get("settlement", {}).get("deals", [])
    }


def csv(row):
    return ",".join(map(str, row))


def source(w, receipts, past):
    routes, queue = structure(w)
    held = balances(past)
    signed = posted(receipts, w)
    docs = {}

    def table(day, name, header, rows):
        docs[f"R{day}/Treasury/{name}.csv"] = (
            header + "\n" + "".join(csv(r) + "\n" for r in rows)
        )

    table(
        0,
        "Directory",
        "branch,house,line",
        [(p, b, line) for p, bs in routes.items() for b, line in bs.items()],
    )
    prices = {}
    for i in range(1, w + 1):
        rows = terms(i)
        table(i, "Market letter", "issue,line,status,flat,spread", rows)
        for r in rows:
            if r[2] == "signed":
                prices[r[1]] = r
    table(w, "Meeting list", "close,branch,slot,base,deal", [(w, *r) for r in queue])
    opening = {
        p: (w, p, held[p], past[-1].get(p, {}).get("net", "-") if past else "-")
        for p in PODS
    }
    table(w, "Cashier", "close,branch,held,previous_net", opening.values())
    marks = bridge.cells(w, routes, table)
    facts = {}
    paths = {}
    for p, i, base, d in queue:
        amount = 0 if d == "-" else signed[d]
        data = dict(
            slot=i,
            base=base,
            deal=d,
            signed=amount,
            held=held[p],
            prices={},
            reserves={},
        )
        path = {"queue": csv((w, p, i, base, d)), "balance": csv(opening[p])}
        if d != "-":
            path["signed"] = [d, amount]
        for b, line in routes[p].items():
            data["prices"][b] = list(prices[line][3:])
            data["reserves"][b] = marks[line][0]
            path[b] = [csv((p, b, line)), csv(prices[line]), *marks[line][1]]
        facts[p] = data
        paths[p] = path
    if w == 5:
        for key in ACCOUNTS:
            wallet = dict(opening_usd=0, draws={})
            for day, receipt in receipts.items():
                if day == "R5":
                    continue
                for r in receipt["settlement"]["deals"]:
                    x = r.get("schedule_receipt", {})
                    y = r.get("schedule_transfer", {})
                    if x.get("account") == key:
                        wallet["opening_usd"] = x["opening_usd"]
                    if y.get("account") == key and y["credit_usd"]:
                        wallet["draws"][r["deal_id"]] = y["credit_usd"]
            facts[key] = wallet
            paths[key] = {"wallet": wallet}
    bridge.collection(w, receipts, facts, paths)
    cover.attach(w, receipts, past, BANKS, table, facts, paths)
    return docs, facts, paths


def solve(facts):
    free = set(BANKS)
    out = {}
    needs = set()
    for p in sorted(PODS, key=lambda p: facts[p]["slot"]):
        row = facts[p]

        def price(b):
            flat, spread = row["prices"][b]
            return (
                flat
                + (row["base"] + row["signed"] + row["reserves"][b][2])
                * spread
                // 10000
            )

        b = min(free, key=lambda b: (price(b), b))
        needs.update(
            (p, k)
            for k in ["queue", "signed", "balance", *free]
            if k != "signed" or row["deal"] != "-"
        )
        out[p] = dict(
            expected=dict(house=b, net=price(b) - row["held"]),
            need=sorted([list(x) for x in needs if x[1] != "balance" or x[0] == p]),
        )
        free.remove(b)
    for k in ACCOUNTS:
        if k in facts:
            a = facts[k]["opening_usd"]
            d = sum(facts[k]["draws"].values())
            out[k] = dict(
                expected=dict(opening_usd=a, drawn_usd=d, remaining_usd=a - d),
                need=[[k, "wallet"]],
            )
    out.update(bridge.requirements(facts))
    out.update(cover.solve(facts, BANKS))
    return out


def display(archive, w, receipts, past):
    if len(past) >= w:
        past = past[: w - 1]
    for name, data in {
        "R0/Treasury/Desk.md": RULES,
        **source(w, receipts, past)[0],
    }.items():
        f = archive / name
        f.parent.mkdir(exist_ok=True, parents=True)
        if not f.exists():
            f.write_text(data)
