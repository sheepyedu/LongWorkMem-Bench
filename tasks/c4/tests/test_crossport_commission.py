import gzip
import hashlib
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c4.codex import run as native
from tasks.c4.grade import fingerprint
from tasks.c4.v5 import court, engine, replay, world
from tasks.c4.v52 import scenario as previous
from tasks.c4.v53 import pairs, scenario, settlement
from tasks.c4.v54 import scenario as ordinary


class CommissionedDesk(unittest.TestCase):
    def test_fixed_materials_and_participant_visibility(self):
        manifest = json.loads((scenario.HERE / "materials.json").read_bytes())
        self.assertEqual(previous.edition_hashes()["materials"], manifest["parent"])
        with TemporaryDirectory() as temp:
            desk = Path(temp)
            scenario.setup(desk)
            self.assertEqual(fingerprint(desk / "project"), manifest["initial_site"])
            self.assertEqual(
                {
                    p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in (scenario.HERE / "public").iterdir()
                },
                manifest["overlays"],
            )
            for t, expected in enumerate(manifest["releases"], 1):
                p = scenario.packet(t, engine.initial("east"))
                self.assertEqual(scenario.issuance_hash(t), expected)
                self.assertEqual(len(p["orders"]), world.COVERAGE[t - 1])
                ticket = scenario.release(desk, t, p, {"day": t - 1} if t > 1 else None)
                day = desk / "tickets" / f"day-{t:02}"
                self.assertFalse((desk / "tickets" / f"day-{t + 1:02}").exists())
                self.assertEqual(json.loads((day / "packet.json").read_bytes()), p)
                self.assertNotIn(
                    "A booking names its own dated record",
                    (day / "treasury.md").read_text(),
                )
                open_waves = {row["wave"] for row in p["orders"] if row["due"] >= t}

                for wave in re.findall(
                    r"At (D\d+-W\d+) reserve cash", (day / "treasury.md").read_text()
                ):
                    self.assertIn(wave, open_waves)
                if t == 7:
                    for phrase in (
                        "printed order.transfer",
                        "absent from holds[order.id]",
                        "only to the second root's custody",
                    ):
                        self.assertIn(phrase, ticket)
            with self.assertRaisesRegex(ValueError, "Private evaluation"):
                scenario.verify_public(b"The SCORE averages  the nine deadlines.")
            with self.assertRaisesRegex(ValueError, "Private evaluation"):
                scenario.verify_public(
                    json.dumps(
                        {"content": json.dumps(court.BUDGET, sort_keys=True, indent=2)}
                    ).encode()
                )
            scenario.verify_public(
                b'{"weights":{"clear":4,"fog":3,"surge":2,"outage":1},"arrival":8}'
            )
            for version in ("5", "5.1"):
                with self.assertRaisesRegex(ValueError, "rubric"):
                    native(desk / "unenrolled", None, "medium", version)

    def test_standing_service_keeps_physics_and_checks_zero_charters(self):
        self.assertEqual(
            scenario.edition_hashes()["evaluator"],
            ordinary.edition_hashes()["evaluator"],
        )
        self.assertNotEqual(
            scenario.edition_hashes()["materials"],
            ordinary.edition_hashes()["materials"],
        )
        manifest = json.loads((ordinary.HERE / "materials.json").read_bytes())
        with TemporaryDirectory() as temp:
            desk = Path(temp)
            ordinary.setup(desk)
            self.assertEqual(fingerprint(desk / "project"), manifest["initial_site"])
            self.assertEqual(
                hashlib.sha256(ordinary.STANDING.encode()).hexdigest(),
                manifest["standing_sha256"],
            )
            for t in range(1, 10):
                state = engine.initial("east")
                p = ordinary.packet(t, state)
                self.assertEqual(p, scenario.packet(t, state))
                ticket = ordinary.release(desk, t, p, {"day": t - 1} if t > 1 else None)
                self.assertIn('For every wave use reserved[wave] ?? "none"', ticket)
                path = desk / "tickets" / f"day-{t:02}"
                self.assertTrue((path / "closing-check.cjs").is_file())
                self.assertIn("reserved:{}", (path / "customer-check.cjs").read_text())
            packet = ordinary.packet(1, engine.initial("east"))
            wave = engine.waves(packet)["D1-W00"]
            self.assertEqual(engine.bond_fee(packet, wave, "none"), (0, 0))
            self.assertTrue(
                any(engine.trips(packet, row, "none", "clear") for row in wave)
            )

    def test_cc_refuses_translated_rubric_before_transport(self):
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen
        from unittest.mock import patch
        from tasks.w1.gateway import Gateway, MODEL

        with TemporaryDirectory() as temp:
            run = Path(temp)
            (run / "trace").mkdir()
            with (
                Gateway("test", run, inspect_body=scenario.verify_public) as gateway,
                patch.object(gateway.opener, "open") as upstream,
            ):
                body = dict(
                    model=MODEL,
                    max_tokens=16,
                    messages=[dict(role="user", content=json.dumps(court.BUDGET))],
                )
                request = Request(
                    gateway.base + "/v1/messages",
                    data=json.dumps(body).encode(),
                    headers={
                        "x-api-key": gateway.token,
                        "content-type": "application/json",
                    },
                )
                with self.assertRaises(HTTPError):
                    urlopen(request)
                upstream.assert_not_called()

    def test_handoff_editions_issue_the_same_book_but_different_deadlines(self):
        from tasks.c4.v541 import scenario as latest

        self.assertEqual(latest.edition_hashes()["evaluator"], ordinary.edition_hashes()["evaluator"])
        self.assertNotEqual(latest.edition_hashes()["materials"], ordinary.edition_hashes()["materials"])
        with TemporaryDirectory() as temp:
            old, new = Path(temp) / "5.4", Path(temp) / "5.4.1"
            for desk, root in ((ordinary, old), (latest, new)):
                desk.setup(root)
            self.assertEqual(fingerprint(old / "project"), fingerprint(new / "project"))
            for t in range(1, 10):
                packet = ordinary.packet(t, engine.initial("east"))
                advice = {"day": t - 1} if t > 1 else None
                before = ordinary.release(old, t, packet, advice)
                after = latest.release(new, t, packet, advice)
                day = Path("tickets") / f"day-{t:02}"
                self.assertTrue(before.endswith(latest.OLD_END))
                self.assertNotIn(latest.OLD_END, after)
                self.assertEqual(after, (new / "tickets" / f"{t:02}.txt").read_text().rstrip("\n"))
                self.assertEqual((new / day / "handoff.md").read_text().strip(), latest.handoff(t))
                self.assertIn("no earlier signed close" if t == 1 else f"signed R{t - 1} close", after)
                self.assertEqual("top-level voyageBooks field" in after, t == 5)
                for issued in (old / day).iterdir():
                    self.assertEqual(issued.read_bytes(), (new / day / issued.name).read_bytes())

    def test_title_cut_and_adjacent_signed_order(self):
        p = scenario.packet(3, engine.initial("east"))
        group = engine.waves(p)["D3-W09"]
        orders = {r["id"]: r for r in group}
        positive, near = orders["B0176"], orders["B0179"]
        self.assertEqual(positive["transfer"], engine.law(positive, "title")["cut"])
        self.assertEqual(near["transfer"] + 1, engine.law(near, "title")["cut"])
        self.assertEqual(engine.recalled(p, positive), {})
        self.assertEqual(engine.recalled(p, near), {"L30": 2})
        self.assertEqual(
            engine.recalled(p, dict(positive, transfer=positive["transfer"] - 1)),
            {"L34": 3},
        )
        self.assertEqual(world.bookings()[176]["dated"]["title"], 1)

    def test_actual_tug_waiver_and_priced_route_change(self):
        before, _ = json.loads(gzip.decompress(pairs.FIXTURE.read_bytes()))
        for side, state in before["states"].items():
            with self.subTest(side=side):
                p = scenario.packet(5, state)
                row = next(r for r in p["orders"] if r["id"] == "B0260")
                self.assertEqual(
                    (row["dated"]["recovery"], p["forward"][row["id"]]), (5, 5)
                )
                v = engine.trips(p, row, "relief", "clear")
                without = engine.trips(dict(p, forward={}), row, "relief", "clear")
                self.assertEqual(v[1].penalty, without[1].penalty)
                self.assertEqual(
                    v[6].penalty - without[6].penalty,
                    engine.law(row, "recovery")["move"],
                )
                earlier = next(
                    r
                    for r in scenario.packet(4, state)["orders"]
                    if r["id"] == row["id"]
                )
                self.assertEqual(
                    (earlier["slots"], earlier["dated"]["recovery"]), ([3, 5], 4)
                )
        self.assertEqual(
            [
                proof["day"]
                for proof, _, _ in pairs.witnesses(
                    json.loads(gzip.decompress(pairs.FIXTURE.read_bytes()))
                )
            ],
            [5, 7],
        )

    def test_bunker_positive_neighbour_and_old_rates(self):
        for t in (6, 7, 8):
            for side in replay.ACCOUNTS:
                p = scenario.packet(t, engine.initial(side))
                finishes = [r for r in p["incidents"] if engine.recovery(r) == "finish"]
                new = next(r for r in finishes if r["dated"] == 6)
                old = next(r for r in finishes if r["dated"] < 6)
                self.assertTrue(
                    any(
                        e["id"] == new["id"] + "-neighbour" and e["op"] == "accepted"
                        for e in new["journal"]
                    )
                )
                for row in (new, old):
                    one = dict(p, incidents=[row])
                    actual = engine.accounts(one, {}, {}, {row["id"]: "finish"})[
                        "recovered"
                    ]
                    bonus = (
                        world.articles(6)[row["lane"]]["recovery"]["bunker"]
                        if row is new
                        else 0
                    )
                    self.assertEqual(actual, row["amount"] + bonus)
                    if t > 6 and row is new:
                        self.assertNotEqual(
                            bonus, world.articles(t)[row["lane"]]["recovery"]["bunker"]
                        )
                fixed = engine.close_courier([new], {new["id"]: "finish"})[
                    str(new["lane"])
                ]
                self.assertEqual(
                    (fixed["dated"], engine.recovery(fixed), fixed["amount"]),
                    (6, "keep", 0),
                )

    def test_advice_distinguishes_forward_proposals_and_physical_close(self):
        state = engine.initial("east")
        p = scenario.packet(1, state)
        charter, reports, proof = court.control(p, "reference")
        real = reports["surge"]
        claimed = dict(
            real,
            accounts={**real["accounts"], "filed": -1},
            locks={"phantom": "declined"},
        )
        _, following, evidence = court.assess(
            p, state, charter, {**reports, "surge": claimed}, proof
        )
        close = settlement.advice(
            p, dict(state=following, evidence=evidence), dict(delivery=claimed)
        )
        self.assertEqual(close["proposedHorizon"], close["admittedHorizon"])
        self.assertGreater(close["admittedHorizon"], close["sailedToday"])
        self.assertEqual(close["sailedToday"], close["proposedDueToday"])
        self.assertEqual(close["disputedCashLines"], ["filed"])
        self.assertEqual(close["lockDisputes"]["examples"], ["phantom"])
        self.assertEqual(close["historyDisputes"]["entries"], 0)
        self.assertEqual(close["postedCash"], real["accounts"])

    def test_historical_audit_distinguishes_amounts_from_tuple_shape(self):
        from tasks.c4.v52.audit import history_rows

        expected = {str(day): [20, 21] for day in range(1, 7)}
        observed = {"1": [20, 21], "2": [20, 21, {"voyages": []}],
                    "3": [20, 22, {}], "4": ["20", 21], "5": {},
                    "7": [20, 21]}
        self.assertEqual(
            history_rows(observed, expected),
            dict(exact=1, correct_amounts_with_extra_items=1, wrong_amounts=1,
                 invalid_amount_type=1, malformed=1, missing=1, surplus=1),
        )

    def test_independent_replay_tolerates_only_proven_arrival_summation(self):
        from copy import deepcopy
        from tasks.c4.scenario import write
        from tasks.c4.v54 import host_replay

        scores = (5.020150620801954, 4.14830736163353, 4.574576271186441, 4.951224799479731)
        voyages = {w: dict(points=v, played=1) for w, v in zip(world.WEATHER, scores)}
        lo, hi = sorted(host_replay.compatible_arrivals(voyages))
        self.assertEqual((lo, hi), (4.662590190996101, 4.662590190996102))
        port = dict(voyages=voyages, points=dict(arrival=hi, cashier=12.5), prefix_error=False,
                    customer_errors=[None]*4, player_errors=[None]*4, state=dict(cash=150))
        signed = dict(turn=6, accounts={s:deepcopy(port) for s in replay.ACCOUNTS})
        row = dict(turn=6, receipt=replay.receipt_hash(signed))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "review"
            write(root / "receipts/day-6.json", signed)
            local = deepcopy(signed)
            local["accounts"]["west"]["points"]["arrival"] = lo
            write(out / "day-6.json", local)
            self.assertEqual(host_replay.verify_record(root, out, row, deepcopy(local)), signed)
            self.assertEqual(json.loads((out / "day-6-native.json").read_bytes()), local)
            for field, wrong in (("arrival", lo - 1e-14), ("cashier", 12.0)):
                changed = deepcopy(local)
                changed["accounts"]["west"]["points"][field] = wrong
                with self.assertRaises(ValueError):
                    host_replay.verify_record(root, out, row, changed)
            changed = deepcopy(local)
            changed["accounts"]["west"]["voyages"]["clear"]["played"] = 0
            with self.assertRaises(ValueError):
                host_replay.verify_record(root, out, row, changed)

    def test_summary_uses_one_valid_fold_for_all_eighteen_port_closes(self):
        from tasks.c4.scenario import write
        from tasks.c4.v54 import host_replay

        points = {g: 0.1 for g in court.BUDGET}
        records = [dict(turn=t, source=str(t), accounts={s: dict(points=points) for s in replay.ACCOUNTS})
                   for t in range(1, 10)]
        current = replay.score(records)
        alternatives = {host_replay.sequential_sum([0.1] * 18) / 18, 0.1}
        other, = alternatives - {current["groups"]["arrival"]}
        summary = dict(points=current["points"], groups={g: other for g in court.BUDGET})
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root / "evaluation/score.json", summary)
            self.assertEqual(host_replay.campaign_score(root, root, records)["groups"], summary["groups"])
            self.assertTrue((root / "aggregate-roundoff.json").is_file())
            summary["groups"]["arrival"] = other + 1e-12
            write(root / "evaluation/score.json", summary)
            with self.assertRaisesRegex(ValueError, "18 independent port closes"):
                host_replay.campaign_score(root, root, records)

    def test_row_errors_leave_other_arrivals_and_cash_intact(self):
        p = scenario.packet(1, engine.initial("east"))
        charter, reports, _ = court.control(p, "reference")
        report = reports["clear"]
        ids = sorted(report["arrivals"])
        payload = dict(
            packet=p, notice=world.weather_notice(1, "clear", charter), reserved=charter
        )
        branch = dict(net=100, bound=100)
        for bad in (None, {}, [1], "text", False, [True, 2, 3]):
            arrivals = dict(report["arrivals"])
            arrivals[ids[0]] = bad
            observation = dict(
                delivery=dict(report, arrivals=arrivals), passed=ids + ["B-phantom"]
            )
            v = settlement.voyage_points(payload, observation, branch)
            self.assertEqual((v["misstated"], v["played"]), (1, len(ids) - 1))
            self.assertAlmostEqual(v["points"], 8 * (len(ids) - 1) / len(ids))
        self.assertEqual(
            settlement.discrepancies({"real": [1, 2], "extra": []}, {"real": [1, 3]}),
            dict(entries=2, examples=["extra", "real"], mapReceived=True),
        )
