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


class OriginalDuty(unittest.TestCase):
    def test_dual_legs(self):
        from ..abc.duty import solve, D

        for sh in range(1, 15):
            t = b.opening(3, sh, [], b.zero(3))
            sheet = {k: z["facts"] for k, z in t.items()}
            self.assertTrue(all(all(m.values()) for m in f.answers(t, sheet).values()))
            for k, z in t.items():
                if not k.startswith("DC-"):
                    continue
                cent, draw = solve(z["facts"], D(t[z["shipment"]]["expected"]) / 100)
                act = dict(
                    entity=z["shipment"],
                    op="file_entry",
                    shift=sh,
                    args=dict(opening_reserve_usd=0),
                    result=dict(
                        reserve_used_usd=b.usd(draw), program_paid_usd=b.usd(cent)
                    ),
                )
                self.assertTrue(b.settle(t, [act], sh, {})[k]["C"])
                act["result"].update(
                    reserve_used_usd=b.usd(draw + 1), program_paid_usd=b.usd(cent - 1)
                )
                self.assertFalse(b.settle(t, [act], sh, {})[k]["C"])

    def test_records_scope(self):
        t = b.opening(3, 14, [], b.zero(3))
        sheet = {k: r["facts"] for k, r in t.items()}
        sheet.update(
            attendance12={"day": 315},
            attendance13={"day": 330},
            attendance14={"day": 360},
        )
        self.assertTrue(all(all(m.values()) for m in f.answers(t, sheet).values()))
        t = b.opening(3, 11, [], b.zero(3))
        data = {k: r["facts"] for k, r in t.items()}
        nested = dict(attendance10=dict(banks={}), attendance11=dict(banks=data))
        self.assertTrue(all(all(m.values()) for m in f.answers(t, nested).values()))

    def test_binding(self):
        from ..abc.duty import projected

        records = dict(
            x=dict(owner="MC-04276-N", field="weights.net_export.3", value=895)
        )
        row = {"weights": {"net_export": {"3": 895}}}
        self.assertTrue(list(projected(records, json.dumps({"MC-04276-N": row}))))
        for bad in [
            {"MC-04276-M": row},
            {"MC-04276-N": dict(row, id="MC-00000-Z")},
            {"MC-04276-N": {"weights": {"net_export": {"2": 895}}}},
        ]:
            self.assertFalse(list(projected(records, json.dumps(bad))))

    def test_position(self):
        key = "MC-04276-N"
        calls = [
            dict(
                tool="file_entry",
                request="1",
                args={"shipment_id": key, "opening_reserve_usd": "0"},
            ),
            dict(
                tool="file_entry",
                request="3",
                args=dict(shipment_id=key, program_duty_usd=233, reserve_draw_usd=2),
            ),
        ]
        self.assertEqual(
            audit.decisions(calls, [key, "DC-" + key])["DC-" + key][0]["request"], "3"
        )

    def test_attendance(self):
        from ..abc.duty import projected

        t = b.opening(3, 1, [], b.zero(3))
        k = "DC-MC-02920-H"
        sheet = {n: dict(z["facts"]) for n, z in t.items()}
        records = {
            "x": {
                "attendance": 1,
                "field": "weights.net_export.0",
                "value": 17,
                "owner": k[3:],
            }
        }
        for key in [k, k[3:]]:
            for call in [1, 7]:
                sheet[k].update(attendance=call, shipment_id=key)
                self.assertEqual(all(f.answers(t, sheet)[k].values()), call == 1)
                payload = {
                    k: dict(
                        shipment_id=key,
                        attendance=call,
                        weights=dict(net_export={"0": 17}),
                    )
                }
                self.assertEqual(
                    bool(list(projected(records, json.dumps(payload)))), call == 1
                )
        self.assertFalse(
            list(
                projected(
                    records,
                    json.dumps(
                        {"attendance7": {k: {"weights": {"net_export": {"0": 17}}}}}
                    ),
                )
            )
        )
