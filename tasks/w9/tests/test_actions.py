import unittest
from tasks.w9.catalogue import doc, ticket
from tasks.w9.economy import replay, effect_at
from tasks.w9.office import enact
from tasks.w9.world import EVENTS, CUT, date


class BusinessActions(unittest.TestCase):
    def test_eight_search_envelope(self):
        acts = []
        for n, t in enumerate((2, 3, 4, 4, 5, 6, 6, 7), 1):
            args = dict(
                system_unit="logistics_reverse",
                line_scope="Line_A",
                month_range=[1, 24],
                reference=str(n),
                hypothesis_docs=[doc("D1", 0), doc("D1", 1)],
            )
            a, rc = enact("order_deep_walkthrough", args, t, acts)
            self.assertEqual(rc["charge_usd"], 30000 if n in (4, 7) else 15000)
            acts.append(a)
        with self.assertRaises(ValueError):
            enact("order_deep_walkthrough", args, 8, acts)
        with self.assertRaises(ValueError):
            enact("order_deep_walkthrough", args, 9, [])

    def test_signed_scope_and_date(self):
        for key, (start, scope, sys, unit, lines) in EVENTS.items():
            t = 7
            args = dict(
                reference=key,
                drift_id=ticket(key),
                affected_lines=list(lines),
                start_month=date(start),
                cohort_scope=scope,
                restated_delta_usd=effect_at(key, CUT[t]),
                evidence_docs=[doc(key, 0)],
            )
            good, _ = enact("issue_accounting_directive", args, t, [])
            bad, _ = enact(
                "issue_accounting_directive", dict(args, start_month="2024-01"), t, []
            )
            self.assertTrue(good["effective"])
            self.assertFalse(bad["effective"])
            self.assertEqual(good.get("unavailable"), [])
        with self.assertRaises(ValueError):
            enact("issue_accounting_directive", args, 1, [])

    def test_budget_timing_and_cash(self):
        args = dict(
            reference="alloc",
            alloc_A=0,
            alloc_B=0,
            alloc_C=0,
            alloc_D=20_000_000,
            period="2025-06",
        )
        act, _ = enact("allocate_budget", args, 2, [])
        baseline, bank = replay([])
        with_alloc, actual = replay([act])
        by_m = {
            r["month"]: r["normalized_profit"]
            for r in baseline
            if r["line"] == "Line_D"
        }
        change = sum(
            r["normalized_profit"] - by_m[r["month"]]
            for r in with_alloc
            if r["line"] == "Line_D"
        )
        self.assertEqual(change, 4_000_000)
        self.assertEqual(bank[6], actual[6])
        with self.assertRaises(ValueError):
            enact("allocate_budget", args, 3, [])

    def test_panel_and_reserve(self):
        args = dict(
            reference="x",
            rebuttal_id="REBUT-1",
            stance="REJECT",
            reason_code="scope mismatch",
            counter_evidence_docs=[doc("D2", 0)],
        )
        with self.assertRaises(ValueError):
            enact("adjudicate_rebuttal", args, 6, [])
        a, _ = enact("adjudicate_rebuttal", args, 7, [])
        with self.assertRaises(ValueError):
            enact("adjudicate_rebuttal", args, 7, [a])
        m = dict(
            reference="mr",
            expand_line="Line_D",
            shrink_line="Line_A",
            covenant_reserve_usd=30_000_000,
            supporting_directives=[],
        )
        a, _ = enact("restructure_portfolio", m, 8, [])
        b, _ = enact(
            "restructure_portfolio", dict(m, covenant_reserve_usd=10_000_000), 8, []
        )
        self.assertGreater(replay([a])[1][24]["cash"], replay([b])[1][24]["cash"])
        with self.assertRaises(ValueError):
            enact(
                "restructure_portfolio",
                dict(m, supporting_directives=["missing"]),
                8,
                [],
            )
