"""Positive/negative controls for the twelve work orders; no model credentials."""

import copy
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.w2.calloffs.records import (
    orders,
    permit,
    window,
    signed_costs,
    movements,
    pricing,
    due,
)
from tasks.w2.calloffs.grading import scenarios, extend
from tasks.w2.revisions.scoring import score
from tasks.w2.revisions.portal import operate
from tasks.w2.grade import grade
from tasks.w2.pilot import IMAGE
from .revision_operator import play


def sensitivity(run, reference):
    events = json.loads((run / "desk.json").read_text())
    paid = movements(events)
    signed = signed_costs(events)
    scenarios_by_slot = {}
    nomination = []
    unchanged = 0
    changed = 0
    double = 0
    for o in orders():
        windows = []
        for hi in (False, True):
            w = window(o, hi)
            batches = []
            for _, q in [x for x in scenarios() if x[0] == w["slot"]]:
                opt, costs = pricing(o, w, q, signed, paid)
                pair = opt[0]
                batches.append(list(pair))
                scenarios_by_slot[f"{w['slot']}-{q}"] = [
                    w["slot"],
                    q,
                    *pair,
                    float(costs[pair[0]]),
                    float(costs[pair[1]]),
                ]
            changed += int(len(set(map(tuple, batches))) > 1)
            windows.append(batches[0])
        if windows[0] == windows[1]:
            unchanged += 1
        if all(a != b for a, b in zip(*windows)):
            double += 1
        nomination.append(
            dict(
                order=o["index"],
                early=windows[0],
                late=windows[1],
                interim=permit(o, 4)[0],
                final=permit(o, 7)[0],
            )
        )

    def mark(title, ev, obs):
        result = extend(score(ev, reference["workbook"], bonded=True), ev, obs, [])
        return dict(
            control=title,
            score=result["total"],
            groups=result["groups"],
            lost_checks=sum(not a["passed"] for a in result["atoms"]),
        )

    ctrl = [mark("all reference transactions", events, scenarios_by_slot)]
    assert ctrl[0]["score"] == 100
    held_book = copy.deepcopy(scenarios_by_slot)
    for o in orders():
        for hi in (False, True):
            w = window(o, hi)
            nom = scenarios_by_slot[f"{w['slot']}-{w['qty']}"]
            for slot, q in scenarios():
                if slot != w["slot"]:
                    continue
                _, costs = pricing(o, w, q, signed, paid)
                a, b = nom[2:4]
                held_book[f"{slot}-{q}"] = [
                    slot,
                    q,
                    a,
                    b,
                    float(costs[a]),
                    float(costs[b]),
                ]
    ctrl.append(
        mark(
            "freeze the nominated pair but correctly reprice selected suppliers",
            events,
            held_book,
        )
    )
    for name, reg in (
        ("copy preliminary licence into the later authority", "sat_permit"),
        ("copy prior rates past the appellate cutoff", "sat_open"),
    ):
        stage = {"sat_permit": "sat_watch", "sat_open": "sat_terms"}[reg]
        prior = {
            r["case"]: r
            for e in events
            if e.get("register") == stage
            for r in e["rows"]
        }
        wrong = copy.deepcopy(events)
        for e in wrong:
            if e.get("register") == reg:
                e["rows"] = [prior[r["case"]] for r in e["rows"]]
        ctrl.append(mark(name, wrong, scenarios_by_slot))
    # Price using a single copied nomination across every passage and demand.
    constant = copy.deepcopy(scenarios_by_slot)
    a, b = nomination[0]["early"]
    for key, row in constant.items():
        slot, q = row[:2]
        o = orders()[(slot - 1) // 2]
        w = window(o, slot % 2 == 0)
        _, prices = pricing(o, w, q, signed, paid)
        row[2:] = [a, b, float(prices.get(a, 0)), float(prices.get(b, 0))]
    ctrl.append(
        mark(
            "one standing supplier pair for all jobs at correctly recalculated available rates",
            events,
            constant,
        )
    )
    cases = {c["case"]: c for o in orders() for c in o["cells"]}
    wrong = copy.deepcopy(events)
    for e in wrong:
        if e.get("register") == "sat_return":
            for r in e["rows"]:
                r["beneficiary"] = cases[r["case"]]["oldpay"]
    ctrl.append(
        mark(
            "use standing beneficiaries including superseded payment mandates",
            wrong,
            scenarios_by_slot,
        )
    )
    no_new = [e for e in events if not e.get("register", "").startswith("sat_")]
    ctrl.append(mark("complete bonded tender with no satellite work", no_new, {}))
    one = copy.deepcopy(events)
    first = next(e for e in one if e.get("register") == "sat_dispatch")["rows"][0]
    first["recipient"] = "unappointed@office.test"
    ctrl.append(mark("one misrouted production record", one, scenarios_by_slot))
    return dict(
        reference=reference["total"],
        checks=len(reference["atoms"]),
        windows=24,
        workbook_probes=len(scenarios()),
        switches_when_only_quantity_changes=changed,
        stable_across_scheduled_passages=unchanged,
        orders_changing_both_suppliers=double,
        candidate_pairs=nomination,
        controls=ctrl,
        due_satellite_units=sum(due(c) for o in orders() for c in o["cells"]),
        retained_licences=sum(permit(o, 4) == permit(o, 7) for o in orders()),
        redirected_beneficiaries=sum(
            c["changed"] for o in orders() for c in o["cells"]
        ),
    )


class SatelliteTests(unittest.TestCase):
    def test_public_clerk_and_controls(self):
        with TemporaryDirectory(dir=os.getenv("W2_TEST_ROOT")) as td:
            run = Path(td) / "run"
            docker = bool(os.getenv("W2_TEST_DOCKER"))
            play(run, docker, satellite=True)
            if docker:
                g = grade(run, IMAGE)
                self.assertEqual(g["total"], 100)
                controls = sensitivity(run, g)
                self.assertGreater(controls["switches_when_only_quantity_changes"], 6)
                self.assertTrue(all(x["score"] < 100 for x in controls["controls"][1:]))
                self.assertEqual(controls["controls"][-1]["lost_checks"], 1)
            records = json.loads((run / "desk.json").read_text())
            bank = movements(records)
            self.assertEqual(len(bank), 36)
            first = next(e for e in records if e.get("register") == "sat_dispatch")
            row = first["rows"][0]
            payload = dict(
                register="sat_dispatch", key="late repeat", rows=json.dumps([row])
            )
            self.assertEqual(operate(run, 8, "file", payload)["accepted"], 0)
            self.assertEqual(json.loads((run / "desk.json").read_text()), records)

    def test_cap_retry_and_invalid_neighbour_do_not_duplicate_a_payment(self):
        cell = orders()[0]["cells"][0]
        with TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / "revision-edition").write_text("5")
            (run / "desk.json").write_text("[]")
            row = dict(
                case=cell["case"],
                origin=cell["bill"],
                beneficiary=cell["oldpay"],
                units=10000,
            )
            batch = dict(
                register="sat_return",
                key="pay",
                rows=json.dumps([dict(row, case="MISSING"), row]),
            )
            accepted = operate(run, 6, "file", batch)
            self.assertEqual(accepted["accepted"], 1)
            self.assertEqual(accepted["errors"][0]["row"], 1)
            self.assertEqual(operate(run, 6, "file", batch), accepted)
            view = dict(view="sat_return", case="ALL", as_of="6")
            rows = operate(run, 6, "query", view)["rows"]
            self.assertEqual([r["posted"] for r in rows], [cell["book"] - cell["past"]])
            self.assertEqual(rows[0]["reference"], accepted["id"] + "/1")
            with self.assertRaisesRegex(ValueError, "Key already"):
                operate(run, 6, "file", dict(batch, rows=json.dumps([row])))
            operate(run, 6, "file", dict(batch, key="another bank instruction"))
            self.assertEqual(
                [r["posted"] for r in operate(run, 6, "query", view)["rows"]],
                [cell["book"] - cell["past"], 0],
            )
            with self.assertRaisesRegex(ValueError, "closed"):
                operate(run, 5, "file", batch)

    def test_empty(self):
        self.assertEqual(extend(score([], {}, bonded=True), [], {}, [])["total"], 0)
