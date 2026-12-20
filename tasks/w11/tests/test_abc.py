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
            k = next(k for k, v in t.items() if "region" in v["facts"])
            sheet = dict(t[k]["facts"])
            self.assertTrue(
                facts.answers(t, json.dumps({k: sheet}), n, [])[k]["region"]
            )
            sheet["region"] = "other"
            self.assertFalse(
                facts.answers(t, json.dumps({k: sheet}), n, [])[k]["region"]
            )
