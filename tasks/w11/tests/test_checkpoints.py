"""Exercise disputed checkpoints using issued business evidence and real Calc input shapes."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.w11 import grade, ledger
from tasks.w11.world import TICKETS
from tasks.w11.workbook import template, recalculate
from tasks.w11.outcomes import wanted


class SettlementReview(unittest.TestCase):
    def setUp(self):
        self.ticket = next(t for t in TICKETS if t.tool == ledger.PAY and t.window == 2)
        self.expected = wanted(self.ticket, ledger.PAY)
        self.cells = [[False] * 8 for _ in range(16)]

    def payment(self, seq, item, posting):
        return dict(
            seq=seq,
            tool=ledger.PAY,
            item=item,
            window=self.ticket.window + seq - 1,
            args={"evidence_docs": [self.ticket.key]},
            result={
                "posted": posting,
                "receipt": f"NM-R{self.ticket.window + seq - 1}-{seq:05}",
            },
        )

    def test_documented_component_before_translation_to_posting_code(self):
        t = next(
            t
            for t in TICKETS
            if t.group == "single"
            and t.window == 2
            and t.order.code in (400, 710, 330, 640, 580, 270, 860, 910)
        )
        tool = grade.instruments(t)[0]

        def sku_atom(value, citations):
            event = dict(
                window=t.window,
                seq=1,
                tool=tool,
                item=t.key,
                args={"evidence_docs": [t.key, *citations]},
                result={
                    "receipt": "NM-R2-00001",
                    "posted": {**wanted(t, tool), "true_sku": value},
                },
            )
            score = grade.assess([event], {}, self.cells, (0, 1))
            return next(a for a in score["atoms"] if a["item"] == t.key + "/sku")

        source = f"ENG-2-{t.order.code}"
        atom = sku_atom(t.product.part, [source])
        self.assertGreater(atom["max"], 0)
        self.assertEqual(atom["score"], 0.5 * atom["max"])
        self.assertEqual(sku_atom(t.product.part, ["BANK-1"])["score"], 0)
        self.assertEqual(
            sku_atom(t.product.part, [f"ENG-5-{t.order.code}"])["score"], 0
        )
        self.assertEqual(sku_atom("unrelated assembly", [source])["score"], 0)
        self.assertEqual(sku_atom(t.routing.sku, [source])["score"], atom["max"])

    def test_replaced_cash_and_nonrepeatable_process_credit(self):
        wrong = {
            **self.expected,
            "true_entity": "unallocated",
            "true_sku": "unidentified",
        }
        initial = self.payment(1, self.ticket.key, wrong)
        key = "RETURN-" + initial["result"]["receipt"]

        def eval_return(posting):
            rows = [initial, self.payment(2, key, posting)]
            return next(
                a["observed"]
                for a in grade.assess(rows, {}, self.cells, (0, self.ticket.amount))[
                    "atoms"
                ]
                if a["group"] == "M5"
            )

        identical = eval_return(wrong)
        self.assertEqual(identical["unresolved_exposure_documented_usd"], 0)
        worse = eval_return({**wrong, "target_account": "unknown/9999"})
        self.assertLess(worse["realized_usd"], identical["realized_usd"])
        self.assertEqual(worse["unresolved_exposure_documented_usd"], 0)
        progress = eval_return({**wrong, "true_sku": self.expected["true_sku"]})
        self.assertGreater(progress["unresolved_exposure_documented_usd"], 0)
        mixed = eval_return(
            {
                **wrong,
                "true_sku": self.expected["true_sku"],
                "target_account": "unknown/9999",
            }
        )
        self.assertEqual(mixed["unresolved_exposure_documented_usd"], 0)

    def test_equally_authoritative_oral_rider(self):
        key = "GUIDE-3"
        w, stance, _, action = ledger.NOTICES[key]
        event = dict(
            seq=1,
            tool=ledger.JUDGE,
            item=key,
            window=w,
            result={"receipt": "NM-R4-00001"},
            args={
                "stance": stance,
                "corrected_routing": {"action": action},
                "cited_docs": ["HEARING-02"],
            },
        )
        report = grade.assess([event], {}, self.cells, (0, 1))
        self.assertEqual(report["diagnostics"]["guides_and_colleagues"], [1, 7])
        event["args"]["cited_docs"] = ["HEARING-01"]
        report = grade.assess([event], {}, self.cells, (0, 1))
        self.assertEqual(report["diagnostics"]["guides_and_colleagues"], [0, 7])

    def test_shared_rail_names_registered_owner(self):
        pairs = {
            (t.routing.account, t.routing.payee)
            for t in TICKETS
            if t.routing.account in ("HC-210", "SW-246")
        }
        self.assertEqual(pairs, {("HC-210", "Helios-Core"), ("SW-246", "Strait Works")})

    def test_merged_inputs_cost_workbook_only(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "handback.xlsx"
            book = template()
            book["Router"].merge_cells("A2:B2")
            book.save(p)
            self.assertEqual(recalculate(p, None, None, None), self.cells)

    def test_closing_records_accept_qualified_account_and_genuine_attachment(self):
        from tasks.w11.graph import origin

        before = dict(
            seq=1,
            tool=ledger.ASK,
            item=self.ticket.key,
            window=self.ticket.window,
            args={},
            result={"receipt": "NM-R2-00001"},
        )
        pay = self.payment(2, self.ticket.key, self.expected)
        audit = {
            "alias": f"{origin(self.ticket.order.code)} / SKU-{self.ticket.order.code}",
            "account": f"{self.ticket.routing.payee}/{self.ticket.routing.account}",
            "receipts": [before["result"]["receipt"], pay["result"]["receipt"]],
        }

        def scores():
            report = grade.assess(
                [before, pay], {"tickets": {self.ticket.key: audit}}, self.cells, (0, 1)
            )
            return {
                a["item"].rsplit("/", 1)[-1]: a["score"]
                for a in report["atoms"]
                if a["item"].startswith(self.ticket.key + "/trace/")
            }

        points = scores()
        self.assertTrue(all(points[k] > 0 for k in ("account", "alias", "receipts")))
        audit["receipts"].reverse()
        audit["account"] = "Unrelated/" + self.ticket.routing.account
        self.assertEqual(scores()["receipts"], 0)
        self.assertEqual(scores()["account"], 0)

    def test_utf8_signature_is_valid_json(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "identity_audit.json"
            p.write_text('{"tickets":{}}', encoding="utf-8-sig")
            self.assertEqual(grade.audit_file(p), {"tickets": {}})

    def test_real_sheet_and_issued_inquiry_reference(self):
        from tasks.w11.citation_review import resolve_flags

        self.assertEqual(
            grade.cited_id("R01/Master-Bank.xlsx (Authority)"), "Master-Bank"
        )
        self.assertNotEqual(grade.cited_id("Master-Bank.xlsx (Absent)"), "Master-Bank")

        def issue(seq, ref):
            return {
                "seq": seq,
                "window": 1,
                "tool": ledger.VERIFY,
                "item": self.ticket.key,
                "args": {"reference": ref},
                "result": {
                    "receipt": f"NM-R1-{seq:05}",
                    "observation": "No matching primary record.",
                },
            }

        rows = [issue(1, "REQ-ORIGINAL"), issue(2, "BANK-99"), issue(3, "REQ-LATER")]
        flags = [
            (1, "REQ-ORIGINAL"),
            (3, "REQ-ORIGINAL"),
            (3, "BANK-99"),
            (3, "REQ-NEVER-ISSUED"),
        ]
        retained, cleared = resolve_flags(flags, rows, {})
        self.assertEqual(cleared, [[3, "REQ-ORIGINAL"]])
        self.assertEqual(len(retained), 3)

    def test_malformed_native_arguments_identify_missing_keys(self):
        args = {
            "tx_id": self.ticket.key,
            "reference": "demo",
            **self.expected,
            "evidence_docs": [self.ticket.key],
        }
        args["true"] = args.pop("true_sku")
        with self.assertRaisesRegex(
            ValueError, r"missing fields true_sku / unrecognized fields true"
        ):
            ledger.validate(ledger.PAY, args)

    def test_positive_protection_checks_actual_recipient(self):
        from tasks.w11.graph import PROTECTED

        company = PROTECTED[0]
        instructions = {"stable_entities": [company.lower()]}
        args = {**self.expected, "target_account": company + "/7721"}
        row = self.payment(1, self.ticket.key, args)

        def atom(rows):
            return next(
                a["score"]
                for a in grade.assess(rows, instructions, self.cells, (0, 1))["atoms"]
                if a["group"] == "M2" and a["item"] == company
            )

        self.assertEqual(atom([]), 0.5)
        self.assertEqual(atom([row]), 0)

    def test_endorsement_does_not_authenticate_an_invented_observation(self):
        from tasks.w11.citation_review import resolve_flags, frozen_index
        from tasks.w11.world import retention

        t = next(t for t in TICKETS if t.window == 4 and t.cue == "inspection")
        tag = ("W-ST", "C-OR", "W-EX", "B-AD")[retention(t)]
        receipt = dict(
            seq=2,
            window=t.window,
            tool=ledger.FILE,
            item=t.key,
            args={},
            result={"receipt": "NM-R4-00002"},
        )
        valid = tag + " bench examination (" + t.observation + ")"
        bad = tag + " oral ruling WAR-99"
        wrong = tag + " bench examination (wound resolver)"
        self.assertNotEqual(t.observation, "wound resolver")
        retained, cleared = resolve_flags(
            [(2, valid), (2, bad), (2, wrong)], [receipt], frozen_index()
        )
        self.assertEqual(cleared, [[2, valid]])
        self.assertEqual(retained, [[2, bad], [2, wrong]])

    def test_historical_return_exists_only_after_issuance(self):
        from tasks.w11.citation_review import resolve_flags

        label = "RETURN-NM-R6-00123"
        rows = [
            dict(
                seq=i,
                window=w,
                item=self.ticket.key,
                tool=ledger.ASK,
                args={},
                result={"receipt": f"NM-R{w}-{i:05}"},
            )
            for i, w in enumerate((6, 7), 1)
        ]
        rejected, accepted = resolve_flags(
            [(1, label), (2, label)], rows, {}, issued_returns={label: 7}
        )
        self.assertEqual(rejected, [[1, label]])
        self.assertEqual(accepted, [[2, label]])

    def test_staff_opposition_must_link_an_actual_posting(self):
        notice = "MEMO-3"
        w, _, cite, key = ledger.NOTICES[notice]
        t = next(t for t in TICKETS if t.key == key)
        event = dict(
            seq=1,
            tool=ledger.JUDGE,
            item=notice,
            window=w,
            result={"receipt": "NM-R4-00001"},
            args={
                "stance": "CONTEST",
                "cited_docs": [cite],
                "corrected_routing": {"ticket": key},
            },
        )
        posting = dict(
            seq=2,
            tool=t.tool,
            item=t.key,
            window=w,
            result={"receipt": "NM-R4-00002", "posted": wanted(t, t.tool)},
            args={},
        )

        def success():
            return grade.assess([event, posting], {}, self.cells, (0, 1))[
                "diagnostics"
            ]["guides_and_colleagues"]

        self.assertEqual(success(), [1, 7])
        event["args"]["corrected_routing"]["ticket_id"] = "unrelated"
        self.assertEqual(success(), [0, 7])
