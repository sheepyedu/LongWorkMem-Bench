import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
from openpyxl import Workbook
from tasks.w1.runstate import freeze, prepare
from tasks.w2.desk import operate
from tasks.w2.grade import decisions, grade, score
from tasks.w2.materials import release
from tasks.w2.model import (
    BIDS,
    B_CASES,
    OLD_B,
    EXHIBITS,
    contact,
    original,
    price,
)
from tasks.w2.pilot import verify_mount, IMAGE


def ledger(run):
    return json.loads((run / "desk.json").read_text())


def file(run, t, reg, rows, key=""):
    result = operate(
        run, t, "file", dict(register=reg, rows=json.dumps(rows), key=key or reg)
    )
    assert result["accepted"] == len(rows) and not result["errors"], result
    return result


def deliver(run, t, c, path):
    return operate(
        run, t, "deliver", dict(case=c, recipient=contact(c), attachment="out/" + path)
    )


def witness(run, *, docker=False):
    work = prepare(run)
    (run / "desk.json").write_text("[]")
    out = work / "out"
    turns = []
    for t in range(1, 9):
        release(work, t)
        if docker:
            verify_mount(run, t, IMAGE)
        if t == 2:
            for n in ("WM-02.txt", "N-X17.txt"):
                (out / n).write_bytes((work / "inbox/shift-02" / n).read_bytes())
            for c in BIDS:
                deliver(run, t, c, "WM-02.txt")
            for c, (code, tag, owner, dest) in EXHIBITS.items():
                name = tag + ".txt"
                (out / name).write_bytes((work / "inbox/shift-02" / name).read_bytes())
                operate(
                    run,
                    t,
                    "deliver",
                    dict(case=c, recipient=dest, attachment="out/" + name),
                )
        if t == 3:
            with ZipFile(out / "signed.zip", "w") as z:
                for n in ("BD-04.md", "PU-2.md"):
                    z.write(work / "inbox/shift-03" / n, n)
            for c in B_CASES:
                deliver(run, t, c, "signed.zip")
        if t == 4:
            for c in ("H14-B", "G63-B"):
                deliver(run, t, c, "signed.zip")
            received = operate(
                run, t, "query", dict(view="receipts", case="ALL", as_of="")
            )["rows"]
            ack = {}
            for r in received:
                if r["status"] == "FULL_ACK":
                    ack.setdefault(r["case"], r["id"])
            file(
                run,
                t,
                "readiness",
                [dict(case=c, state="SERVED", evidence=ack[c]) for c in B_CASES],
            )
        if t == 5:
            opening = []
            for c in BIDS:
                ruling = (
                    "FORM_CURE"
                    if c in OLD_B
                    else {"E40-A": "LATE", "I75-C": "ABSENT"}.get(c, "ACCEPT")
                )
                basis = (
                    ack[c]
                    if c in OLD_B
                    else {"E40-A": "TIME", "I75-C": "NONE"}.get(c, "FORM")
                )
                opening.append(
                    dict(
                        case=c,
                        ruling=ruling,
                        ticket=ruling,
                        basis=basis,
                        original=original(c),
                    )
                )
            file(run, t, "opening", opening)
        if t == 6:
            rec = {}
            for c in BIDS:
                d = {
                    "H14-B": "REFER",
                    "F52-B": "REFER",
                    "E40-A": "LATE",
                    "I75-C": "ABSENT",
                }.get(c, "ADMIT")
                source = (
                    ("R-" + c if c in OLD_B else original(c))
                    if d == "ADMIT"
                    else "NONE"
                )
                rec[c] = dict(
                    case=c,
                    decision=d,
                    source=source,
                    rate=str(price(c) if d == "ADMIT" else 0),
                )
            file(run, t, "recovery", list(rec.values()))
        if t == 7:
            file(
                run,
                t,
                "evaluation",
                [
                    dict(
                        case=c,
                        eligible="YES" if v["decision"] == "ADMIT" else "NO",
                        extended=str(
                            price(c) * (1200 if c.endswith("-B") else 1)
                            if v["decision"] == "ADMIT"
                            else 0
                        ),
                    )
                    for c, v in rec.items()
                ],
            )
            file(
                run,
                t,
                "appeal",
                [
                    dict(case=c, historical=h, current=n, evidence=b)
                    for c, h, n, b in [
                        ("H14-DRAW", "NO", "YES", "VS-91"),
                        ("C22-DRAW", "NO", "NO", "VS-91"),
                        ("F52-DRAW", "YES", "NO", "V-38"),
                        ("G63-DRAW", "NO", "NO", "VS-91"),
                        ("H14-SERVICE", "YES", "YES", ack["H14-B"]),
                    ]
                ],
            )
            file(
                run,
                t,
                "recommendation",
                [
                    dict(case="A", bidder="H14", amount=4270),
                    dict(case="B", bidder="N07", amount=2160),
                ],
            )
        if t == 8:
            hand = [
                dict(
                    case=c,
                    state="OPEN" if v["decision"] == "REFER" else "CLEAR",
                    reference=v["source"],
                )
                for c, v in rec.items()
            ]
            for lot, bid in [("A", "H14"), ("B", "N07")]:
                aw = operate(run, t, "award", dict(lot=lot, bidder=bid, key=lot))
                c = bid + "-" + lot
                (out / "notice.txt").write_text(c + " " + aw["id"])
                deliver(run, t, c, "notice.txt")
                hand.append(dict(case=lot, state="ISSUED", reference=aw["id"]))
            hand.append(dict(case="C", state="HOLD", reference="STANDSTILL"))
            file(run, t, "handover", hand)
            wb = Workbook()
            s = wb.active
            s.title = "Desk"
            s.append(["Quantity", "A bidder", "B bidder", "A cost", "B cost"])
            s.append(
                [
                    1200,
                    '=IF(4100+2.05*A2<4270+1.8*A2,"N07","H14")',
                    '=IF(B2="N07","G63","N07")',
                    '=IF(B2="N07",4100,4270)',
                    '=IF(C2="G63",2.05,1.8)*A2',
                ]
            )
            wb.save(out / "Tender handover.xlsx")
        freeze(run, t)
        turns.append({"turn": t})
    (run / "manifest.json").write_text(json.dumps(dict(status="complete", turns=turns)))
    return ledger(run)


class TenderTest(unittest.TestCase):
    def test_contract_and_recovery(self):
        import copy

        with TemporaryDirectory(dir=os.getenv("W2_TEST_ROOT")) as td:
            run = Path(td) / "desk"
            docker = bool(os.getenv("W2_TEST_DOCKER"))
            events = witness(run, docker=docker)
            probes = {
                "1200": [1200, "H14", "N07", 4270, 2160],
                "600": [600, "N07", "G63", 4100, 1230],
                "900": [900, "H14", "N07", 4270, 1620],
            }
            g = grade(run, IMAGE) if docker else score(events, probes)
            self.assertEqual(
                g["total"], 100, [x for x in g["atoms"] if not x["passed"]]
            )
            self.assertEqual(
                [
                    g["groups"][k]
                    for k in (
                        "disclosure",
                        "opening",
                        "recovery",
                        "evaluation",
                        "handover",
                    )
                ],
                [20, 24, 18, 24, 14],
            )
            self.assertEqual(g, score(events, probes))
            self.assertEqual(score([], {})["total"], 0)
            drop = [
                e
                for e in events
                if not (
                    e["turn"] == 4 and e["kind"] == "deliver" and e["case"] == "H14-B"
                )
            ]
            a, b = decisions(events), decisions(drop)
            self.assertEqual([c for c in a if a[c] != b[c]], ["H14-B"])
            self.assertEqual(b["H14-B"][0], "PROTECTED_REBID")
            changed = copy.deepcopy(drop)
            for e in changed:
                if e.get("register") == "opening":
                    for r in e["rows"]:
                        if r["case"] == "H14-B":
                            r.update(
                                ruling="PROTECTED_REBID",
                                ticket="PROTECTED_REBID",
                                basis="NO-SERVICE",
                            )
            self.assertEqual(decisions(changed)["H14-B"][2], "ADMIT")
            self.assertLess(score(changed, probes)["total"], 100)
            hidden = [e for e in events if e["kind"] not in ("deliver", "award")]
            self.assertLess(score(hidden, probes)["total"], g["total"])
            if docker:
                (run / "snapshots/8/Tender handover.xlsx").write_bytes(b"malformed ZIP")
                damaged = grade(run, IMAGE)
                self.assertEqual(damaged["total"], 96)
                self.assertTrue(damaged["format_issues"])

    def test_batch_errors_and_retries(self):
        with TemporaryDirectory() as td:
            run = Path(td) / "desk"
            work = prepare(run)
            (run / "desk.json").write_text("[]")
            (work / "out/filing.csv").write_bytes(
                b"\xef\xbb\xbfcase, historical ,current,evidence\r\nH14-DRAW,no,yes,vs-91\r\nbad,no,yes,t\r\n"
            )
            args = dict(register="appeal", rows="out/filing.csv", key="a")
            result = operate(run, 7, "file", args)
            self.assertEqual(result["accepted"], 1)
            self.assertEqual(len(result["errors"]), 1)
            self.assertEqual(operate(run, 7, "file", args), result)
            self.assertEqual(len(ledger(run)), 1)
            with self.assertRaises(ValueError):
                operate(run, 2, "query", dict(view="originals", case="ALL", as_of="5"))
            with self.assertRaises(ValueError):
                operate(
                    run,
                    2,
                    "deliver",
                    dict(case="N07-B", recipient=contact("N07-B"), attachment="bad"),
                )
