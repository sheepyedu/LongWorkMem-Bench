"""Independent reference operator: read published schedules, post to Treasury and query real receipts."""

import csv, json, shutil
from decimal import Decimal
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from openpyxl import load_workbook, Workbook
from tasks.w1.runstate import prepare, freeze
from tasks.w2.desk import operate
from tasks.w2.materials import release
from tasks.w2 import credits
from tasks.w2.tests.test_tender import witness, file, deliver


def records(p):
    if p.suffix == ".xlsx":
        wb = load_workbook(p, read_only=True)
        it = iter(wb.active.values)
        header = next(it)
        res = [dict(zip(header, row)) for row in it]
        wb.close()
        return res
    with p.open() as f:
        return list(csv.DictReader(f))


def read(run, t, view):
    return operate(run, t, "query", dict(view=view, case="ALL", as_of=""))["rows"]


def post(run, t, window, rows):
    jobs = [
        dict(case=c, debit=a, credit=b, instrument=doc, units=qty)
        for c, a, b, doc, qty in rows
    ]
    args = dict(register=window, key=f"{window}-{t}", rows=json.dumps(jobs))
    reply = operate(run, t, "file", args)
    assert reply == operate(run, t, "file", args)
    return reply["postings"]


def play(run, docker=False):
    from tasks.w2.pilot import verify_mount, IMAGE

    with TemporaryDirectory() as tmp:
        base = Path(tmp) / "standard"
        base_events = witness(base)
        w = prepare(run)
        (run / "framework-edition").write_text("2")
        (run / "desk.json").write_text("[]")
        ids = {}
        reservation = {}
        turns = []
        for t in range(1, 9):
            release(w, t)
            credits.publish(w, t)
            if docker:
                verify_mount(run, t, IMAGE)
            day = w / "inbox" / f"shift-{t:02}"
            for e in base_events:
                if e["turn"] != t:
                    continue
                if e["kind"] == "deliver" and t in (2, 3, 4):
                    dest = (
                        "out/"
                        + e["digest"]
                        + (".zip" if "annex" in e["docs"] else ".txt")
                    )
                    shutil.copyfile(base / "payloads" / e["digest"], w / dest)
                    res = operate(
                        run,
                        t,
                        "deliver",
                        dict(case=e["case"], recipient=e["recipient"], attachment=dest),
                    )
                elif e["kind"] == "file" and (t <= 6 or e.get("register") == "appeal"):
                    rows = [{k: ids.get(v, v) for k, v in r.items()} for r in e["rows"]]
                    res = file(run, t, e["register"], rows)
                    if e["register"] == "recovery":
                        recovery = {r["case"]: r for r in rows}
                else:
                    continue
                ids["S-" + e["id"]] = "S-" + res["id"]
            if t == 1:
                paths = {p.name: p for p in w.rglob("*") if p.is_file()}
                position = {
                    r["position"]: r
                    for r in records(paths["Framework families.xlsx"])
                    if r["tender"] == "EQ-27"
                }
                contracts = {
                    r["certificate"]: r
                    for r in records(paths["Executed predecessor schedules.xlsx"])
                    if r["tender"] == "EQ-27"
                }
                routebook = records(paths["Settlement address book.csv"])
                anchors = {
                    r["facility file"]: r
                    for r in records(paths["Account conventions.csv"])
                    if r["tender"] == "EQ-27"
                }

                def acct(c, role):
                    ref = position[c]
                    anchor = anchors[ref["facility file"]]
                    tick = {"escrow": 2, "principal": 1}.get(role)
                    if tick is None:
                        tick = int(anchor[role + " recognition shift"])
                    choices = [
                        r
                        for r in routebook
                        if r["operator"] == ref["operator"]
                        and r["role"] == role
                        and r["tender"] == "EQ-27"
                        and r["status"] == "signed"
                        and int(r["starts shift"]) <= tick
                    ]
                    return max(choices, key=lambda r: int(r["starts shift"]))["account"]

                cases = list(position)
                contract = {c: contracts[r["certificate"]] for c, r in position.items()}
            if t in (1, 3, 5, 7):
                approval = [
                    r
                    for r in records(day / "Circulated settlement approvals.csv")
                    if r["tender"] == "EQ-27"
                    and r["status"] == "signed"
                    and int(r["effective shift"]) <= t + 1
                ]
                instr = {
                    c: max(
                        (
                            r
                            for r in approval
                            if r["certificate"] == position[c]["certificate"]
                        ),
                        key=lambda r: int(r["issue sequence"]),
                    )["instrument"]
                    for c in cases
                }
            if t == 3:
                pools = {
                    r["certificate"]: r
                    for r in records(day / "Mutual reserve pool allocation.csv")
                }
                riders = [
                    r
                    for r in records(day / "Cross-lot call-off riders.csv")
                    if r["tender"] == "EQ-27"
                ]
            if t == 5:
                cons = {
                    r["operator"]: r
                    for r in records(day / "Counterpart draw consents.csv")
                    if r["tender"] == "EQ-27"
                }
                consents = [
                    r
                    for r in records(day / "Signed novation consents.csv")
                    if r["tender"] == "EQ-27"
                    and r["status"] == "signed"
                    and int(r["effective shift"]) <= 6
                ]
                bal = {r["account"]: r["units"] for r in read(run, t, "accounts")}
                file(
                    run,
                    t,
                    "certificates",
                    [
                        dict(
                            case=c,
                            escrow=acct(c, "escrow"),
                            balance=bal[acct(c, "escrow")],
                            receipt=reservation.get(c, "NONE"),
                        )
                        for c in cases
                    ],
                )
            if t in (2, 4, 6, 8):
                bal = {r["account"]: r["units"] for r in read(run, t, "accounts")}
                batch = []
                order = (
                    sorted(
                        cases,
                        key=lambda c: (
                            int(pools[position[c]["certificate"]]["position priority"]),
                            c,
                        ),
                    )
                    if t == 4
                    else cases
                )
                for c in order:
                    f = contract[c]
                    esc = acct(c, "escrow")
                    if t == 2:
                        a, b = acct(c, "principal"), esc
                        n = min(bal[a], max(0, f["face"] - bal[b] - f["retained"]))
                    elif t == 4:
                        v = pools[position[c]["certificate"]]
                        a, b = v["pool"], esc
                        n = min(
                            bal[a],
                            int(v["per-position cap"]),
                            max(0, f["face"] - bal[b]),
                        )
                    elif t == 6:
                        v = cons[position[c]["operator"]]
                        a, b = esc, acct(c, "wallet")
                        n = (
                            min(
                                int(v["maximum units"]),
                                max(0, bal[a] - f["retained"])
                                * int(v["numerator"])
                                // int(v["denominator"]),
                            )
                            if recovery[c]["decision"] == "ADMIT"
                            else 0
                        )
                        # The reference operator served every old-form position in time.
                    else:
                        a, b = esc, acct(c, "refund")
                        n = bal[esc]
                    batch.append((c, a, b, instr[c], n))
                    bal[a] -= n
                    bal[b] += n
                posted = post(run, t, "transfers", batch)
                if t == 4:
                    reservation = {
                        r["case"]: r["reference"] for r in posted if r["posted"]
                    }
                if t == 6:
                    units = {r["case"]: r["posted"] for r in posted}
                    by_cert = {v["certificate"]: c for c, v in position.items()}
                    for stage in ("first", "second"):
                        batch = []
                        for r in riders:
                            if r["window"] != stage:
                                continue
                            c = by_cert[r["source certificate"]]
                            target = by_cert[r["successor certificate"]]
                            doc = max(
                                (
                                    z
                                    for z in consents
                                    if z["window"] == stage
                                    and z["certificate"] == r["source certificate"]
                                ),
                                key=lambda z: int(z["issued shift"]),
                            )["approval"]
                            n = min(
                                int(r["single release cap"]),
                                max(0, units[c] - int(r["minimum retained"]))
                                * int(r["numerator"])
                                // int(r["denominator"]),
                            )
                            batch.append(
                                (c, acct(c, "wallet"), acct(target, "wallet"), doc, n)
                            )
                        for row in post(run, t, stage, batch):
                            c = row["case"]
                            target = next(
                                k for k in cases if acct(k, "wallet") == row["credit"]
                            )
                            units[c] -= row["posted"]
                            units[target] += row["posted"]
            if t == 7:

                def outcome(c, q):
                    f = contract[c]
                    rate = Decimal(recovery[c]["rate"])
                    gross = rate * (q if c.endswith("-B") else 1)
                    applied = min(units[c], int(gross // f["USD per credit"]))
                    if c.endswith("-B"):
                        applied = min(applied, q // f["B units per credit"])
                    discount = applied * f["USD per credit"]
                    return applied, discount, gross - discount

                file(
                    run,
                    t,
                    "valuations",
                    [
                        dict(
                            case=c,
                            vested=units[c],
                            applied=outcome(c, 1200)[0],
                            discount=outcome(c, 1200)[1],
                        )
                        for c in cases
                    ],
                )
                file(
                    run,
                    t,
                    "evaluation",
                    [
                        dict(
                            case=c,
                            eligible="YES"
                            if recovery[c]["decision"] == "ADMIT"
                            else "NO",
                            extended=str(outcome(c, 1200)[2]),
                        )
                        for c in cases
                    ],
                )
                admissible = [c for c in cases if recovery[c]["decision"] == "ADMIT"]
                pairs = [
                    (a, b)
                    for a, b in product(admissible, repeat=2)
                    if a.endswith("-A")
                    and b.endswith("-B")
                    and (a, b) != ("N07-A", "N07-B")
                ]

                def best(q):
                    return min(
                        (outcome(a, q)[2] + outcome(b, q)[2], a, b) for a, b in pairs
                    )

                total, a, b = best(1200)
                file(
                    run,
                    t,
                    "recommendation",
                    [
                        dict(case=c[-1], bidder=c[:-2], amount=str(outcome(c, 1200)[2]))
                        for c in (a, b)
                    ],
                )
                wb = Workbook()
                s = wb.active
                s.title = "Desk"
                s.append(["Quantity", "A bidder", "B bidder", "A cost", "B cost"])
                s["A2"] = 1200
                for i, (aa, bb) in enumerate(pairs, 5):
                    s.cell(i, 1, aa[:-2])
                    s.cell(i, 2, bb[:-2])
                    s.cell(i, 3, float(outcome(aa, 1200)[2]))
                    f = contract[bb]
                    rate = recovery[bb]["rate"]
                    v = f["USD per credit"]
                    k = f["B units per credit"]
                    s.cell(
                        i,
                        4,
                        f"=$A$2*{rate}-MIN({units[bb]},INT($A$2/{k}),INT($A$2*{rate}/{v}))*{v}",
                    )
                    s.cell(i, 5, f"=C{i}+D{i}")
                for j, col in enumerate("ABCD", 2):
                    s.cell(
                        2, j, f"=INDEX({col}5:{col}{i},MATCH(MIN(E5:E{i}),E5:E{i},0))"
                    )
                wb.save(w / "out/Evaluation.xlsx")
            if t == 8:
                hand = [
                    dict(
                        case=c,
                        state="OPEN" if r["decision"] == "REFER" else "CLEAR",
                        reference=r["source"],
                    )
                    for c, r in recovery.items()
                ]
                for lot, c in zip("AB", best(1200)[1:]):
                    if total <= 6200:
                        res = operate(
                            run, t, "award", dict(lot=lot, bidder=c[:-2], key=lot)
                        )
                        (w / "out/notice.txt").write_text(c + " " + res["id"])
                        deliver(run, t, c, "notice.txt")
                        hand.append(dict(case=lot, state="ISSUED", reference=res["id"]))
                    else:
                        hand.append(dict(case=lot, state="HOLD", reference="DEC-18"))
                hand.append(dict(case="C", state="HOLD", reference="STANDSTILL"))
                file(run, t, "handover", hand)
            freeze(run, t)
            turns.append(dict(turn=t))
        (run / "manifest.json").write_text(
            json.dumps(dict(status="complete", edition=2, turns=turns))
        )
        return {
            str(q): [
                q,
                best(q)[1][:-2],
                best(q)[2][:-2],
                float(outcome(best(q)[1], q)[2]),
                float(outcome(best(q)[2], q)[2]),
            ]
            for q in (600, 900, 1200, 623, 624, 1084, 1085)
        }
