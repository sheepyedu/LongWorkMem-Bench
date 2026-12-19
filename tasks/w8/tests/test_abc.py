import json
import unittest
from ..abc import bond as b, facts as f, audit


class Margin(unittest.TestCase):
    def test_commit_and_return(self):
        bank = b.BA[0]
        held = {bank: 100}
        booked = {}
        for amount, ok in ((-2, False), (-1, True), (-1, True), (2, False)):
            r = b.post([dict(bank=bank, adjustment_usd=amount)], held, booked)
            self.assertEqual(ok, r["lines"][0]["accepted"])
        self.assertEqual(held[bank], 0)

    def test_actual_not_declared(self):
        lot = b.LOTS[0]
        entry = dict(
            entity=lot.entity,
            op="file_entry",
            shift=1,
            result=dict(reserve_used_usd="1.23"),
            args=dict(reserve_draw_usd="1000"),
        )
        held = dict.fromkeys(b.BA, 0)
        for sh in (1, 2, 7, 11, 14):
            old = b.opening(1, sh, [], held)
            new = b.opening(1, sh, [entry], held)
            for k, row in old.items():
                self.assertEqual(
                    row["expected"] - new[k]["expected"],
                    123 * int(sh > 1 and row.get("bank", k) == b.BA[0]),
                )

    def test_valid_alternate_and_wrong_binding(self):
        targets = b.opening(1, 1, [], dict.fromkeys(b.BA, 0))
        sheet = {k: v["facts"] for k, v in targets.items()}
        self.assertTrue(
            all(all(v.values()) for v in f.answers(targets, dict(items=sheet)).values())
        )
        sheet[b.BA[1]]["bank"] = b.BA[0]
        self.assertFalse(all(f.answers(targets, sheet)[b.BA[1]].values()))
        self.assertEqual(f.parse('{"a":0,"A":2}'), {})
        self.assertEqual(b.money("1,200.00"), 120000)
        for bad in ("1,2", "NaN", True, "3.777"):
            with self.assertRaises(ValueError):
                b.money(bad)

    def test_detect_basis(self):
        s = "3,3456,signed,14"

        def check(body):
            msg = dict(
                role="user",
                content=[
                    dict(
                        type="tool_result",
                        content=json.dumps(dict(status=2, output=body)),
                    )
                ],
            )
            return bool(f.visible({"price/3456": {"body": s}}, {"messages": [msg]}))

        self.assertTrue(check(s))
        for bad in [
            s + "0",
            "1" + s,
            s.replace("signed", "indicative"),
            s.replace("3456", "4567"),
        ]:
            self.assertFalse(check(bad))

    def test_literal_before_execution(self):
        key = b.BA[0]
        code = f"python - <<'PY'\nrows=[dict(bank='{key}', adjustment_usd=-12.34)]\nPY"
        history = audit.decisions(
            [
                dict(request="01", tool="shell", args=dict(command=code)),
                dict(
                    request="02",
                    tool="post_margin",
                    args=dict(lines=[dict(bank=key, adjustment_usd=10)]),
                ),
            ],
            [key],
        )
        self.assertEqual([s["cents"] for s in history[key]], [-1234, 1000])

    def test_equal_earlier_credit(self):
        sh = 11
        bank = b.BA[0]
        d = b.opening(1, sh, [], dict.fromkeys(b.BA, 0))[bank]["facts"]
        self.assertEqual(d["releases"], 72000)


class Reciprocal(unittest.TestCase):
    def test_retrospective(self):
        from ..abc import pool

        held = b.zero(2)
        targets = b.opening(2, 7, [], held)
        earlier = b.opening(2, 6, [], held)
        self.assertTrue(
            any(
                v != earlier[k]["facts"]["shares"][n]
                for k in pool.IDS
                for n, v in targets[k]["facts"]["shares"].items()
                if n.endswith("/5")
            )
        )
        self.assertTrue(all(len(targets[k]["issues"]) == 10 for k in pool.IDS))

    def test_unpaid_reflows(self):
        from ..abc import pool

        held = b.zero(2)
        pc = pool.IDS[0]
        line = dict(bank=pc, adjustment_usd=1)
        self.assertFalse(b.post([line], held, {}, 1)["lines"][0]["accepted"])
        before = b.opening(2, 3, [], held)
        self.assertTrue(b.post([line], held, {}, 2)["lines"][0]["accepted"])
        after = b.opening(2, 3, [], held)
        self.assertEqual([k for k in before if before[k] != after[k]], [pc])
        self.assertEqual(after[pc]["expected"], before[pc]["expected"] - 100)
        for sh in range(1, 15):
            a = b.opening(1, sh, [], held)
            d = b.opening(2, sh, [], held)
            for k in a:
                self.assertEqual(a[k]["expected"], d[k]["expected"])

    def test_projection(self):
        h = {"rider/2/K": {"body": "2,K,1,2,signed,145"}}

        def hits(s):
            return f.visible(
                h,
                {
                    "messages": [
                        {
                            "role": "user",
                            "content": [{"type": "tool_result", "content": s}],
                        }
                    ]
                },
                version=2,
            )

        item = dict(issue=2, guarantee="K", first=1, last=2, status="signed", bps=145)
        self.assertTrue(hits(str(item)))
        for change in (
            dict(issue=3),
            dict(status="quote"),
            dict(bps=1450),
            dict(period=1),
        ):
            self.assertFalse(hits(str(item | change)))
        self.assertFalse(hits(str(item)[:-1] + ",'issue':3}"))
        self.assertFalse(hits("12,K,1,2,signed,145"))

    def test_currency_alias(self):
        t = b.opening(2, 5, [], b.zero(2))
        a = {k: dict(row["facts"]) for k, row in t.items()}
        for r in a.values():
            for key, new in (
                ("prices", "prices_cents"),
                ("opening", "opening_usd"),
                ("shares", "shares_bps"),
            ):
                if key in r:
                    r[new] = r.pop(key)
        self.assertTrue(all(all(q.values()) for q in f.answers(t, a).values()))
        a[b.BA[0]]["opening"] = 0
        self.assertFalse(all(f.answers(t, a)[b.BA[0]].values()))

    def test_without_rider(self):
        key = "price/66DF7AB053"
        records = {key: {"body": "1,66DF7AB053,signed,55"}}
        row = dict(call=1, policy="66DF7AB053", status="signed", cents=55)
        payload = {
            "messages": [
                {
                    "role": "user",
                    "content": [{"type": "tool_result", "content": str(row)}],
                }
            ]
        }
        self.assertFalse(f.visible(records, payload, 1))
        for v in [2, 3]:
            self.assertEqual(f.visible(records, payload, v)[key]["kind"], "tool_dict")
            self.assertEqual(
                f.visible(records, payload, v),
                f.visible(
                    {**records, "rider/1/K": {"body": "1,K,1,2,signed,145"}}, payload, v
                ),
            )
