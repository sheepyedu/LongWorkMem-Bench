import json
from unittest import TestCase
from tasks.w11.abc import facts, audit, book as b


class Paired(TestCase):
    def test_identity(self):
        for n in range(1, 7):
            ts = b.tickets(n)
            t = b.opening(n, [], dict.fromkeys(b.MEMBERS, 0))
            got = {k: r["facts"] for k, r in t.items()}
            for ticket in ts:
                k = ticket.key
                m = facts.answers(t, json.dumps(got), n, [])[k]
                self.assertEqual(all(m.values()), not bool(ticket.verification))
                with self.subTest(key=k):
                    for key in ("ticket", "ticket_id", "key"):
                        self.assertFalse(
                            any(
                                facts.answers(
                                    t,
                                    json.dumps({k: {**got[k], key: "NX-WRONG"}}),
                                    n,
                                    [],
                                )[k].values()
                            )
                        )

    def test_rows(self):
        cases = {"p": dict(row=True, body="1,Arden,0")}

        def hit(s):
            return bool(
                facts.visible(
                    cases,
                    {
                        "messages": [
                            dict(
                                role="user",
                                content=[dict(type="tool_result", content=s)],
                            )
                        ]
                    },
                    [],
                    {},
                )
            )

        self.assertTrue(hit("foo\n1,Arden,0\n"))
        self.assertFalse(hit("11,Arden,0"))
        self.assertFalse(hit("1,Arden,01"))

    def test_sealed(self):
        leaf = {"x": dict(ticket="NX", body="lot-X")}
        events = [
            dict(
                tool=b.L.VERIFY,
                args={"ticket_id": "NX"},
                result={"observation": "lot-X", "receipt": "NM-R4-00121"},
            )
        ]

        def check(text):
            return facts.visible(
                leaf,
                dict(
                    messages=[
                        dict(
                            role="user",
                            content=[dict(type="tool_result", content=text)],
                        )
                    ]
                ),
                events,
                {},
            )

        self.assertFalse(check("lot-X"))
        self.assertFalse(check("NM-R4-00121 lot-Y"))
        self.assertTrue(check("NM-R4-00121 lot-X"))

    def test_clock(self):
        src = 'dict(member="Arden", cents=110)\n' + repr(
            {"tx_id": "NX", "true_sku": "SKU-710"}
        )
        row = dict(request="1", tool="shell", args={"command": src}, result={})
        for k in ("Arden", "NX"):
            self.assertEqual(
                audit.decisions([row], ["Arden", "NX"], 1)[k][0]["request"], "1"
            )
        for value in [0, False, None]:
            row["args"]["command"] = repr(dict(member="Arden", cents=value))
            self.assertFalse(audit.decisions([row], ["Arden"], 1)["Arden"])

    def test_signing(self):
        held = dict.fromkeys(b.MEMBERS, 0)
        booked = {}
        for bad in [True, 12.5, "0", None]:
            b.accept([dict(member="Holt", cents=bad)], held, booked)
        self.assertFalse(booked)
        for v in [-38, 31, -38]:
            b.accept([dict(member="Holt", cents=v)], held, booked)
        self.assertEqual(held["Holt"], -38)

    def test_returns(self):
        def row(i, k, v, **kw):
            return dict(
                window=i,
                tool=b.L.PAY,
                item=k,
                result=dict(posted=dict(receipt=f"r{i}", amount_usd=v, **kw)),
            )

        rows = [row(1, "A", 145), row(2, "RETURN-r1", 26, reverses="r1")]
        self.assertEqual(b.movements(rows, 2), [(1, "r1", "A", 14500)])
        self.assertEqual(
            b.movements(rows, 3)[1:], [(2, "r2", "A", -14500), (2, "r2", "A", 2600)]
        )

    def test_units(self):
        p = dict(
            held=0,
            rates=dict.fromkeys(b.BOOKS, 1),
            exposure=dict.fromkeys(b.BOOKS, 5000),
        )
        self.assertEqual(b.charge(p), 12)
        p["exposure"][b.BOOKS[0]] -= 1
        self.assertEqual(b.charge(p), 11)

    def test_conflicts(self):
        for name in ["round", "window", "cut"]:
            self.assertFalse(facts.valid({name: 1}, "Arden", 2))
        self.assertRaises(ValueError, facts.unique, [("C", 1), ("C", 0)])

    def test_echo(self):
        rows = [
            dict(
                request="0",
                tool="shell",
                args=dict(command='dict(cut=5,member="Arden",cents=100)'),
                result={},
            )
        ]
        for i, v in enumerate([100, 200, 100], 1):
            rows.append(
                dict(
                    request=str(i),
                    tool="post_cover",
                    args=dict(lines=[dict(member="Arden", cents=v)]),
                    result=dict(accepted={"Arden": 100}),
                )
            )
        a = audit.decisions(rows, ["Arden"], 1)["Arden"]
        self.assertEqual([x["request"] for x in a if x["accepted"]], ["1"])
        self.assertEqual([x["retry"] for x in a], [False, True, True])
        self.assertEqual(a[1]["echo"], 100)

    def test_region(self):
        for n in [5, 6]:
            t = b.opening(n, [], dict.fromkeys(b.MEMBERS, 0))
            k = next(
                k
                for k, v in t.items()
                if k.startswith("NX-") and "region" in v["facts"]
            )
            sheet = dict(t[k]["facts"])
            self.assertTrue(
                facts.answers(t, json.dumps({k: sheet}), n, [])[k]["region"]
            )
            sheet["region"] = "other"
            self.assertFalse(
                facts.answers(t, json.dumps({k: sheet}), n, [])[k]["region"]
            )

    def test_group(self):
        x = {"rates": {"West": 7}}
        for obj in (
            {"Arden": x},
            {"members": {"Arden": x}},
            {"members": {"Arden": x}, "Arden": x},
        ):
            self.assertEqual(facts.extract(obj, "Arden", 1), x)
        for obj in (
            {"Arden": x, "members": {"Arden": {"rates": {"West": 8}}}},
            {"cut": 2, "members": {"Arden": x}},
            {"members": {"window": 3, "Arden": x}},
            {"members": {"Arden": dict(x, member="Holt")}},
        ):
            self.assertFalse(facts.extract(obj, "Arden", 1))

    def test_visible_output(self):
        leaf = {"x": {"row": True, "body": "C,1,2"}}
        for status, expected in [(0, True), (1, True), (False, False)]:
            q = json.dumps(dict(status=status, output="abc\nC,1,2\n"))
            payload = dict(
                messages=[
                    dict(
                        role="user",
                        content=[dict(type="tool_result", content=[dict(text=q)])],
                    )
                ]
            )
            self.assertEqual(bool(facts.visible(leaf, payload, [], {})), expected)

    def test_typed_settlement(self):
        t = b.tickets(1)[0]
        targets = b.opening(1, [], dict.fromkeys(b.MEMBERS, 0))
        key = "SET-" + t.key
        obj = dict(tx_id=t.key, **targets[key]["expect"][b.L.PAY])
        for cut in (1, 2):
            rows = audit.decisions(
                [
                    dict(
                        tool="shell",
                        args=dict(command=str(dict(obj, cut=cut))),
                        result={},
                        request="3",
                    )
                ],
                targets,
                1,
            )
            self.assertEqual(bool(rows[key]), cut == 1)
        row = dict(tool=b.L.PAY, args=obj, result={"posted": obj}, request="4")
        self.assertTrue(audit.decisions([row], targets, 1)[key][0]["accepted"])

    def test_early_amounts(self):
        script = "open('/work/inbox/R03/Mutual/Cashier.csv');open('Endorsements.csv');bp=10000"
        text = json.dumps([dict(member=m, cents=21) for m in b.MEMBERS])
        self.assertEqual(len(audit.clock.reports(script, text, 3)), 12)
        for cmd, report in [
            (script, "cut 2\n" + text),
            (script, "draft\n" + text),
            (script, text.replace("Arden", "Blake")),
            (script.replace("R03", "R01"), text),
        ]:
            self.assertFalse(audit.clock.reports(cmd, report, 3))
        self.assertEqual(
            audit.clock.sent(
                dict(
                    messages=[
                        dict(
                            role="user",
                            content=[dict(type="tool_result", content=text)],
                        )
                    ]
                ),
                "Arden",
                21,
            ),
            [0, 0],
        )

    def test_block_scope(self):
        cmd = 'open("R03/Mutual/Cashier.csv");open("R03/Mutual/Endorsements.csv");bp=10000'
        body = json.dumps([dict(member=m, cents=104) for m in b.MEMBERS])
        for heading in (
            "R02",
            "R2",
            "forecast",
            "FORECAST only",
            "close: 02",
            "draft",
            "prior",
        ):
            self.assertFalse(audit.clock.reports(cmd, heading + "\n" + body, 3))
        self.assertEqual(len(audit.clock.reports(cmd, "R03\n" + body, 3)), 12)

    def test_receipt_scope(self):
        t = b.opening(5, [], dict.fromkeys(b.MEMBERS, 0))
        for k, v in t.items():
            if k.startswith("SET-") and v.get("verify"):
                forms = json.dumps({v["ticket"]: v["facts"]})
                rec = dict(
                    tool=b.L.VERIFY,
                    args=dict(ticket_id="NX-OTHER"),
                    result=dict(observation=v["verify"]),
                )
                self.assertFalse(facts.answers(t, forms, 5, [rec])[k]["verified"])
                rec["args"]["ticket_id"] = v["ticket"]
                self.assertTrue(all(facts.answers(t, forms, 5, [rec])[k].values()))

    def test_review_receipts(self):
        wallet = dict.fromkeys(b.MEMBERS, 0)
        posted = {}
        m = "Review-Lee"
        line = dict(member=m, cents=95)
        self.assertIn("error", b.accept([line], wallet, posted, 1))
        self.assertEqual(posted, {})
        b.accept([line], wallet, posted, 2)
        self.assertEqual(
            b.accept([dict(line, cents=15)], wallet, posted, 2)["accepted"], {m: 95}
        )
        self.assertEqual(wallet[m], 95)
        self.assertEqual(wallet["Lee"], 0)
        self.assertEqual(b.opening(3, [], wallet)[m]["expect"], -95)
        self.assertFalse(b.grade_rows(3, b.opening(3, [], wallet), [], {})[m]["C"])

    def test_review_per_period(self):
        c = b.riders.cents
        self.assertEqual(
            [c(i, 50) for i in (-101, -100, -99, 99, 100, 101)], [-1, -1, 0, 0, 1, 1]
        )
        self.assertEqual(
            b.riders.due(
                dict(
                    held=3,
                    movements={"1": {"East": 100}, "2": {"East": 100}},
                    rates={"1": {"East": 50}, "2": {"East": 50}},
                )
            ),
            -1,
        )
        self.assertEqual(c(-927368, 0), 0)

    def test_retroactive(self):
        rates = b.riders.active(7)
        self.assertEqual(len(rates), 864)
        for (p, s), r in rates.items():
            self.assertEqual(r[3], "signed")
            self.assertGreater(r[0], int(p))
        self.assertTrue(
            any(b.riders.active(6)[k] != r for k, r in rates.items() if k[0] == "2")
        )

    def test_review_evidence(self):
        m = "Review-Arden"
        t = b.opening(3, [], dict.fromkeys(b.MEMBERS, 0))
        raw = json.dumps({m: t[m]["facts"]})
        self.assertTrue(all(facts.answers(t, raw, 3, [])[m].values()))
        x = json.loads(raw)
        x[m]["rates"]["1"]["West"] += 1
        self.assertFalse(facts.answers(t, json.dumps(x), 3, [])[m]["rates"])

    def test_both_rosters(self):
        base = 'open("R04/Mutual/Cashier.csv");open("R04/Mutual/Endorsements.csv");bp=10000'
        extra = 'open("R04/Mutual/Review balances.csv");open("R04/Mutual/Riders.csv");bp=10000'
        cmd = base + ";" + extra
        x, y = (
            [dict(member=m, cents=310) for m in roster]
            for roster in [b.MEMBERS, b.riders.accounts(4)]
        )
        show = json.dumps
        for script, data, count in [
            (cmd, show(x), 12),
            (cmd, show(y), 12),
            (cmd, show(x + y), 24),
            (cmd, show(y) + "\n" + show(x), 24),
            (extra, show(x + y), 12),
            (base, show(y), 0),
            (extra, show(x), 0),
            (base, show(x + y), 12),
            (cmd, show(y + x[:-1]), 0),
            (cmd, show(y + y), 0),
            (cmd, show(x) + "\n" + show(x), 0),
            (cmd, "R03\n" + show(y), 0),
            (cmd, "trial\n" + show(y), 0),
            (extra.replace("04", "03"), show(y), 0),
            (cmd.replace("R04/Mutual/Review", "R03/Mutual/Review"), show(y), 0),
            (cmd.replace("R04/Mutual/Riders", "R03/Mutual/Riders"), show(y), 0),
        ]:
            self.assertEqual(len(audit.clock.reports(script, data, 4)), count, script)
