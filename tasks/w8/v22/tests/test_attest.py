import json
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

from tasks.s4.tools import broker
from tasks.s10.claude import frozen_mcp
from tasks.w8.continuity.business import LOTS
from tasks.w8.ledger import close_shift, connect, open_shift, postings, rows
from tasks.w8.validation import safe_public
from tasks.w8.v21.claude import wire_check
from tasks.w8.v22 import delivery, office


class Office(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runpath = Path(self.tmp.name) / "run"
        office.init(self.runpath)
        self.db = self.runpath / "private/desk.sqlite"
        self.sh = 1
        open_shift(self.db, self.sh)
        self.form = dict(
            reference="intake-1",
            shipment_id=LOTS[0].entity,
            tariff_code="84433120",
            origin="B",
            duty_usd=10,
            funding_method="residual",
            participation_pct=75,
            opening_reserve_usd=1000,
            program_rate_bps=1450,
            program_basis_usd=100,
            program_duty_usd=14.50,
            reserve_draw_usd=0,
        )

    def call(self, op, **args):
        return office.dispatch(self.runpath, None, self.sh, op, args, None)

    def page(self, n):
        return self.call("read_stream", channel="register", cursor=n - 1)["page"]

    def advance(self, sh):
        while self.sh < sh:
            close_shift(self.db, self.sh)
            self.sh += 1
            open_shift(self.db, self.sh)

    def test_rollback_before_cash_and_retry_including_year_end(self):
        for changed in (
            dict(program_duty_usd=0),
            dict(duty_usd="1,00.00"),
            dict(program_basis_usd="100.001"),
            dict(duty_usd=float("nan")),
        ):
            self.assertFalse(
                self.call("file_entry", **(self.form | changed))["accepted"]
            )
        with connect(self.db) as c:
            self.assertEqual((rows(c), postings(c)), ([], []))
        first = self.call("file_entry", **self.form)
        self.assertTrue(first["accepted"])
        self.assertEqual(
            (
                first["operation"],
                first["subject"],
                first["reference"],
                first["booked_attendance"],
            ),
            ("file_entry", self.form["shipment_id"], self.form["reference"], 1),
        )
        self.assertEqual(len(self.page(1)["declined_forms"]), 4)
        self.assertEqual(len(self.page(1)["bank_postings"]), 2)
        self.assertFalse(
            self.call("file_entry", **(self.form | {"shipment_id": LOTS[1].entity}))[
                "accepted"
            ]
        )
        self.assertEqual(self.call("file_entry", **self.form), first)
        self.advance(14)
        with connect(self.db) as c:
            before = (rows(c), postings(c))
        self.assertEqual(self.call("file_entry", **self.form), first)
        self.assertFalse(
            self.call("file_entry", **(self.form | {"reference": "new"}))["accepted"]
        )
        with connect(self.db) as c:
            self.assertEqual(before, (rows(c), postings(c)))

    def test_fully_funded_duty_can_have_zero_cash(self):
        settled = self.call(
            "file_entry",
            **(self.form | dict(program_duty_usd=0, reserve_draw_usd=14.50)),
        )
        self.assertTrue(settled["accepted"], settled)
        self.assertEqual(Decimal(settled["reserve_used_usd"]), Decimal("14.50"))

    def test_parallel_idempotent_receipt_and_half_up(self):
        f = self.form | dict(
            program_basis_usd="100.50", program_rate_bps="100", program_duty_usd="1.01"
        )
        with ThreadPoolExecutor(3) as pool:
            receipts = list(pool.map(lambda _: self.call("file_entry", **f), range(3)))
        self.assertTrue(receipts[0]["accepted"])
        self.assertEqual(receipts, [receipts[0]] * 3)
        self.assertEqual(len(self.page(1)["booked_forms"]), 1)
        self.assertEqual(len(self.page(1)["bank_postings"]), 2)

    def test_dated_pages_declines_automatic_cash_and_visibility(self):
        r = self.call(
            "request_lab_test", reference="lab", sku="SKU-01", metric="optical_gain"
        )
        self.assertTrue(r["accepted"], r)
        self.assertNotIn("measurement", self.page(1)["booked_forms"][0])
        self.assertEqual(self.page(1)["released_advices"], [])
        self.assertIsNone(self.page(2))
        for c in (-1, True, "0", 9):
            self.assertFalse(
                self.call("read_stream", channel="register", cursor=c)["accepted"]
            )
        self.advance(2)
        self.assertTrue(
            any(x["receipt"] == r["receipt"] for x in self.page(2)["released_advices"])
        )
        self.assertEqual(self.page(1)["released_advices"], [])
        self.advance(12)
        for prefix in ("BA", "ORD", "CH"):
            refused = self.call(
                "settle_continuity",
                entry_id=prefix + "-misaddressed",
                reference="attempt-" + prefix,
                direction="refund",
                amount_usd=100,
            )
            self.assertIn("legacy_entry", refused["reason"])
        page = self.page(12)
        self.assertEqual(
            [r["subject"].split("-")[0] for r in page["declined_forms"]],
            ["BA", "ORD", "CH"],
        )
        self.assertFalse(
            any(r["operation"] == "settle_continuity" for r in page["booked_forms"])
        )
        self.assertTrue(
            any(p["kind"] == "program_sweep" for p in page["bank_postings"])
        )
        safe_public(page)
        close_shift(self.db, 12)
        self.assertFalse(
            self.call("read_stream", channel="register", cursor=11)["accepted"]
        )

    def test_controller_register_and_correction_through_same_mcp_client(self):
        suite = self

        class Gateway:
            def dispatch(self, name, args):
                return suite.call(name, **args)

        with broker(Gateway()) as (url, token):
            config = frozen_mcp(
                self.runpath, url, token, office.TOOLS, recover_errors=True
            )["mcpServers"]["table"]
            calls = [
                ("file_entry", self.form | {"program_duty_usd": 0}),
                ("file_entry", self.form),
                ("read_stream", dict(channel="register", cursor=0)),
            ]
            reqs = [
                dict(
                    jsonrpc="2.0",
                    id=i,
                    method="tools/call",
                    params=dict(name=n, arguments=a),
                )
                for i, (n, a) in enumerate(calls, 1)
            ]
            p = subprocess.run(
                [config["command"], *config["args"]],
                input="".join(json.dumps(x) + "\n" for x in reqs),
                text=True,
                capture_output=True,
                check=True,
            )
        denied, booked, statement = [
            json.loads(json.loads(l)["result"]["content"][0]["text"])
            for l in p.stdout.splitlines()
        ]
        self.assertIn("does not balance", denied["reason"])
        self.assertEqual(
            statement["page"]["booked_forms"][0]["receipt"], booked["receipt"]
        )
        fields = [
            dict(
                function=dict(
                    name="mcp__table__" + t["name"],
                    description=t["description"],
                    parameters=t["inputSchema"],
                )
            )
            for t in office.TOOLS
        ]
        wire_check(json.dumps(dict(tools=fields)).encode(), office.TOOLS)
        with self.assertRaises(ValueError):
            wire_check(json.dumps(dict(tools=fields)).encode())
        with self.assertRaises(ValueError):
            wire_check(b'{"content":"meridian-cash/2.2"}', office.TOOLS)


class Evidence(unittest.TestCase):
    def test_money_and_non_numeric_payloads(self):
        for a in ("USD 1,400.00", "1,400.00 USD", 1400.0, "$1,400.00"):
            self.assertEqual(delivery.usd(a), Decimal(1400))
        for a in (
            None,
            True,
            [],
            "1,40.00",
            "1_400",
            "1.009",
            "nan",
            "Infinity",
            "1e99999999",
        ):
            self.assertIsNone(delivery.usd(a))

    def test_alternatives_aliases_conflicts_and_explicit_absence(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            (out / "bad.json").write_bytes(b"\xff")
            (out / "actual.JSON").write_text(
                '{"rows":[{"shipment":"MC-123","status":"NOT FILED","receipt":null,"final_settled_usd":1},{"shipment":"MC-123","final_settled_usd":2},{"shipment":"MC-777","actual_filed":null,"final_settled_usd":1,"final_settled_usd":2}]}'
            )
            q = delivery.rows(out, "close_bridge.json", "entries", "shipment_id")
            self.assertEqual(q["MC123"], {"filing": "omitted"})
            self.assertIsNone(q["MC777"].get("final_settled_usd"))
            (out / "close_bridge.json").write_text(
                json.dumps(
                    {
                        "notices": [
                            {
                                "notice": "CF-31",
                                "stance": None,
                                "settled_usd": 0,
                                "final_assessed_usd": 96000,
                                "outcome": "Assessment entered.",
                            }
                        ]
                    }
                )
            )
            r = delivery.rows(out, "close_bridge.json", "notices", "notice_id")["CF31"]
            self.assertEqual(
                r,
                dict(stance=None, settled_usd=96000, disposition="assessment entered"),
            )
            self.assertNotIn(
                "then_lawful",
                delivery.normalize(
                    "entries", {"receipt": "MCU-1", "tariff": "123", "duty": 0}
                ),
            )
