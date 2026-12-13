"""Matched instruments, independent folio slots and archived edition replay."""

from collections import defaultdict
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest

from tasks.s11.controls import play
from tasks.s11.game import Town
from tasks.s11.registry import CASES, EDITION, LEGACY_EDITION, SEATS, make_sources
from tasks.s11.replay import replay
from tasks.s11.run import digest
from tasks.s11.world import PEOPLE, SEED


def wrong_first_booking(panel, args, town, reader):
    if town.windows == 1:
        first, other = args["orders"]
        job = reader.jobs[first["ticket"]]
        eligible = {w for w, _ in reader.options(job, 1)}
        first["witness"] = next(
            w for w in PEOPLE if w not in eligible and w != other["witness"]
        )


def old_slot_rule(panel, args, town, reader):
    """Keep the exact calendar, replace only the exhibit using edition 5 slots."""
    if panel["phase"] != "evening":
        return
    for order in args["orders"]:
        k = order["ticket"]
        g = reader.grant(reader.jobs[k], panel["service_day"])
        co = g["co_desk"]
        partner = CASES[(CASES.index(co) + 1) % len(CASES)]
        first = 1 + 2 * (SEATS.index(g["review_seat"]) % 2) + int(co > partner)
        candidates = [
            x
            for x in panel["depositions"][k]
            if int(x["exhibit"].rsplit("-", 1)[1]) in (first, first + 4)
        ]
        choose = min if g["sampling"] == "first sworn" else max
        order["exhibit"] = choose(candidates, key=lambda x: x["sequence"])["exhibit"]


class AuthorityTests(unittest.TestCase):
    def test_frozen_sources_and_trace(self):
        fingerprints = {
            LEGACY_EDITION: "c8c05372f168a66246f9a95c381c540eba9df2561929fba4dcc68f888489bb71",
            EDITION: "137b17edb01feec074918ae31eb070794a08ad174950c70ec1f662799200deee",
        }
        for edition, expected in fingerprints.items():
            self.assertEqual(digest(make_sources(edition=edition)), expected)
        with self.assertRaises(ValueError):
            Town(edition="unknown")
        with TemporaryDirectory() as tmp:
            archive = (
                Path(__file__).resolve().parents[3] / "rollout/s11/flash-cc.tar.gz"
            )
            with tarfile.open(archive) as bundle:
                bundle.extractall(tmp, filter="data")
            root = Path(tmp) / "flash-cc-01"
            town, report = replay(root)
            self.assertEqual(town.edition, LEGACY_EDITION)
            self.assertEqual(report, json.loads((root / "score.json").read_text()))
            manifest = root / "manifest.json"
            manifest.write_text(
                json.dumps(dict(json.loads(manifest.read_text()), edition=EDITION))
            )
            with self.assertRaisesRegex(ValueError, "Panel 1"):
                replay(root)

    def test_matched_branches(self):
        for seed in (SEED, 812301):
            t = Town(seed)
            first_wins = defaultdict(set)
            for j in t.jobs:
                chain = t.law.local_grant(j, j["start"])["chain"]
                labels = defaultdict(list)
                for day, deed in t.law.deeds[j["ticket"]]:
                    shape = tuple(sorted(deed["patch"]))
                    labels[day, shape].append(deed["id"] in chain)
                self.assertEqual(len(labels), 3)
                for (_, shape), decisions in labels.items():
                    self.assertCountEqual(decisions, [True, False])
                    first_wins[shape].add(decisions[0])
            self.assertTrue(
                all(outcomes == {True, False} for outcomes in first_wins.values())
            )
            for kind in ("exchanges", "stays", "remedy-riders", "liens", "novations"):
                rows = t.law.by_kind[kind]
                self.assertEqual({t.law.signed(d, r) for d, r in rows}, {True, False})
                for day, row in rows:
                    if not t.law.signed(day, row):
                        self.assertNotIn((day, row), t.law.active(kind, row["term"][0]))

    def test_numbering_and_lost_booking(self):
        self.assertEqual(
            play(hook=old_slot_rule, edition=LEGACY_EDITION)[1]["total"], 100
        )
        for seed in (SEED, 812301):
            self.assertEqual(play(seed)[1]["total"], 100)
            missed = play(seed, hook=wrong_first_booking)[1]
            self.assertEqual(
                (missed["qualified"], missed["delivered"], missed["total"]),
                (83, 83, 99),
            )
            by_slot = play(seed, hook=old_slot_rule)[1]
            self.assertEqual(by_slot["qualified"], 84)
            self.assertLess(by_slot["delivered"], 25)
