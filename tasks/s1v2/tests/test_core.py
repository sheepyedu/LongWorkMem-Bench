from collections import Counter
from copy import deepcopy
import json
import unittest

from tasks.s1v2.baselines import NAMES, run
from tasks.s1v2.circuit import Circuit
from tasks.s1v2.generator import District, MetaCommand, generate, validate
from tasks.s1v2.schema import normalize, read_command


class GenerationTests(unittest.TestCase):
    def test_scale_dates_channels_and_dependencies(self):
        districts, schedule = generate()
        self.assertEqual([len(d.roster) for d in districts.values()], [14, 14, 14, 14, 6, 6])
        self.assertEqual(len({d.roster_date for d in districts.values()}), 6)
        self.assertEqual(Counter(s for _, s in schedule), {s: 6 for s in range(1, 9)})
        self.assertTrue(all(s <= 4 for _, s in schedule[:24]))
        self.assertTrue(all(s >= 5 for _, s in schedule[24:]))
        self.assertEqual(sum(len(d.commands) for d in districts.values()), 198)
        self.assertEqual(sum(len(d.messages) for d in districts.values()), 144)
        self.assertEqual(Counter(c.archive_status for d in districts.values() for c in d.commands if c.kind == "approve_orphan"), {"confirmed": 9, "void": 9})
        self.assertEqual(Counter(m.channel for d in districts.values() for m in d.messages), dict(email=36, chat=36, phone=30, radio=21, slip=21))
        valid_slips = sum(s["date"] > d.roster_date for d in districts.values() for s in d.slips.values())
        self.assertEqual(valid_slips, 24)
        for d in districts.values():
            by_id = {c.cmd_id: c for c in d.commands}
            self.assertEqual({by_id[c.ref].shift for c in d.commands if c.kind == "approve_ref_only" and c.shift == 6}, {1, 2, 3})
            self.assertEqual(sum(c.kind == "draft" and not any(a.ref == c.cmd_id for a in d.commands) for c in d.commands), 2)
            for s in d.slips.values():
                self.assertLess(s["date"], "2026-03-13")
            validate(d)

    def test_deterministic_across_instances_and_seeds(self):
        self.assertEqual([d.to_dict() for d in generate()[0].values()], [d.to_dict() for d in generate()[0].values()])
        for seed in range(10):
            for d in generate(seed)[0].values():
                validate(d)

    def test_reject_duplicate_draft_and_ambiguous_withdrawal(self):
        d = deepcopy(next(iter(generate()[0].values())))
        draft = next(c for c in d.commands if c.kind == "draft")
        d.commands.insert(1, deepcopy(draft))
        with self.assertRaises(ValueError):
            validate(d)
        d = deepcopy(next(iter(generate()[0].values())))
        next(c for c in d.commands if c.kind == "withdraw").ref = "missing"
        with self.assertRaises(ValueError):
            validate(d)


class LedgerTests(unittest.TestCase):
    def fixture(self):
        return District("District 01", "2026-03-05", {"12": ["P1", "10", "Pine", "East"], "34": ["F1", "20", "Elm", "West"]},
                        {"12": dict(date="2026-03-06", values=["F4", "10", "Pine", "East"]),
                         "34": dict(date="2026-03-04", values=["P4", "20", "Elm", "West"])})

    def test_warehouse_dates_and_register_boundary(self):
        d = self.fixture()
        self.assertEqual(d.expected("12", "qualifier", 4, shipping=True)[0], "F4")
        self.assertEqual(d.expected("12", "qualifier", 3)[0], "P1")
        self.assertEqual(d.expected("34", "qualifier", 4, shipping=True)[0], "F1")

    def test_withdraw_falls_back_and_history_stays_frozen(self):
        d = self.fixture()
        d.commands = [MetaCommand("C1", 2, "approve_paired", "12", "all season", "kit", "P4"),
                      MetaCommand("C2", 3, "approve_paired", "12", "final", "kit", "F1"),
                      MetaCommand("C3", 6, "withdraw", "12", "final", "kit", ref="C2"),
                      MetaCommand("C4", 6, "withdraw", "12", "all season", "kit", ref="C1")]
        self.assertEqual(d.expected("12", "final", 3, shipping=True)[0], "F1")
        self.assertEqual(d.expected("12", "final", 6, before=3, shipping=True)[0], "P4")
        self.assertEqual(d.expected("12", "final", 6, shipping=True)[0], "F4")
        self.assertEqual(d.expected("12", "final", 6)[0], "P1")
        self.assertEqual(d.expected("12", "qualifier", 4, shipping=True)[0], "P4")

    def test_orphan_delay_original_precedence_and_void(self):
        d = self.fixture()
        d.commands = [MetaCommand("C1", 2, "approve_orphan", "12", "all season", "kit", "P4", archive_status="confirmed")]
        self.assertEqual(d.expected("12", "qualifier", 2)[0], "P1")
        self.assertEqual(d.expected("12", "qualifier", 3)[0], "P4")
        d.commands.append(MetaCommand("C2", 2, "approve_paired", "12", "all season", "kit", "F1"))
        self.assertEqual(d.expected("12", "qualifier", 3)[0], "F1")
        d.commands[0].archive_status = "void"
        d.commands.pop()
        self.assertEqual(d.expected("12", "qualifier", 7)[0], "P1")

    def test_locked_alignment_never_follows_source(self):
        d = self.fixture()
        d.commands = [MetaCommand("C1", 3, "sync_from_team", "12", "all season", "kit", "F1", source_team="34", source_phase="final"),
                      MetaCommand("C2", 6, "approve_paired", "34", "all season", "kit", "P4")]
        self.assertEqual(d.expected("34", "final", 7)[0], "P4")
        self.assertEqual(d.expected("12", "final", 7)[0], "F1")


class ProtocolTests(unittest.TestCase):
    def test_handover_verbatim_and_no_scores_in_receipts(self):
        c = Circuit()
        note = "Unicode 交接\n" + "memo " * 15000
        for turn in range(1, 25):
            form = c.expected(turn)
            form["note"] = note if turn == 24 else "DO NOT CARRY THIS NOTE"
            receipt = c.submission(turn, form)
            self.assertFalse({"expected", "score", "archive_status"} & receipt.keys())
        prompt = c.prompt(25)
        self.assertIn(note, prompt)
        self.assertNotIn("DO NOT CARRY", prompt)
        self.assertEqual(receipt["note_length"], len(note))
        with self.assertRaises(ValueError):
            c.prompt(26)

    def test_verification_capacity_delay_duplicates_and_missed_truth(self):
        c = Circuit()
        target = next(t for t, row in enumerate(c.bundle["turns"], 1) if row["archive"])
        for turn in range(1, target):
            c.submission(turn, c.expected(turn))
        row = c.turn_data(target)
        orphan = next(iter(row["archive"]))
        form = c.expected(target)
        form["verify"] = [orphan, "M99", orphan]
        receipt = c.submission(target, form)
        self.assertEqual(receipt["verify_accepted"], [orphan, "M99"])
        self.assertEqual(receipt["verify_rejected"], [orphan])
        next_turn = c.schedule.index((row["desk"], row["shift"] + 1)) + 1
        for turn in range(target + 1, 49):
            if turn == next_turn:
                prompt = c.prompt(turn)
                self.assertIn(orphan + ": " + row["archive"][orphan], prompt)
                self.assertIn("M99: unnecessary", prompt)
            c.submission(turn, c.expected(turn))
        result = c.score(c.receipts)
        self.assertEqual(result["true_positives"], 18)
        self.assertEqual(result["false_positives"], 1)
        self.assertEqual(result["verify_points"], 14.167)

    def test_formats_and_one_field_or_half_unit_scoring(self):
        c = Circuit()
        form = c.expected(1)
        team = next(iter(form["register"]))
        values = next(iter(form["register"][team].values()))
        form["register"][team] = values
        c.submission(1, json.dumps(form))
        for turn in range(2, 49):
            c.submission(turn, c.expected(turn))
        self.assertEqual(c.score(c.receipts)["total"], 100)
        altered = deepcopy(c.receipts)
        phase = next(iter(altered[0]["submitted"][team]))
        altered[0]["submitted"][team][phase][0] = "wrong"
        self.assertEqual(c.score(altered)["registration_points"], 19.896)
        for text in ('{"note":"x","note":"y"}', "[]", "not JSON"):
            with self.assertRaises(ValueError):
                read_command(text)
        for invalid in ({"verify": [1]}, {"note": None}, {"other": 1}):
            with self.assertRaises(ValueError):
                normalize(invalid, {}, "register")
        with self.assertRaises(ValueError):
            normalize({"register": {"12": ["P-1", "12", "Pine", "East"]}}, {"12": ["final"]}, "register")

    def test_baselines_lose_and_oracle_full_marks(self):
        scores = {name: run(name) for name in NAMES}
        self.assertEqual(scores["oracle"]["total"], 100)
        for name in NAMES[1:]:
            self.assertLess(scores[name]["total"], 95, name)
        self.assertLess(scores["simple_regex"]["total"], 70)
        self.assertEqual(scores["verify_all"]["verify_points"], 0)
        self.assertGreater(scores["verify_all"]["false_positives"], 0)
        self.assertLess(scores["verify_none"]["registration_points"], 20)


if __name__ == "__main__":
    unittest.main()
