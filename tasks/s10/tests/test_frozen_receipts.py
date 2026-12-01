"""Keep the published, differently conditioned seats reproducible through UI changes."""

import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest

from tasks.codex_trace import read_messages
from tasks.s10.league import League
from tasks.s10.replay import replay
from tasks.s10.run import digest
from tasks.s10.scoring import grade, reserve_delivery
from tasks.s10.tests.test_public_waves import verify_waves


class FrozenReceiptsTests(unittest.TestCase):
    def test_frozen_actions_and_all_scores_across_editions(self):
        root = Path(__file__).resolve().parents[3] / "rollout" / "s10"
        for name, submitted, stopped in (
            ("deepseek-cc", 5, 26),
            ("deepseek-cold", 8, 31),
        ):
            with self.subTest(name=name), TemporaryDirectory() as tmp:
                with tarfile.open(root / f"edition3.1-{name}.tar.gz") as archive:
                    archive.extractall(tmp, filter="data")
                dest = Path(tmp) / name
                old, score = replay(dest)
                self.assertEqual(
                    digest(score), digest(json.loads((dest / "score.json").read_text()))
                )
                meta = json.loads((dest / "manifest.json").read_text())
                logs = iter(read_messages(dest / "trace/actions.jsonl"))
                new = League()
                packets, closures = [], []
                last = 0
                for w in meta["windows"]:
                    turn = w["index"]
                    if turn == 17 and meta["condition"] == "cold":
                        new.book.clear()
                    packets.append(new.start(turn))
                    while last < w["last_seq"]:
                        row = next(logs)
                        new.tool(row["tool"], row["args"])
                        last += 1
                    closures.append(new.last if new.locked else new.finish())
                self.assertEqual(grade(new), score)
                self.assertEqual(
                    verify_waves(packets, closures)["lanes"],
                    sum(sum(r["reserve"]["stopped"]) for r in old.history[16:]),
                )
                summary = reserve_delivery(new.history)
                self.assertEqual(
                    (summary["submitted"], summary["stopped_waves"]),
                    (submitted, stopped),
                )
                self.assertEqual(
                    summary["submitted_stop_rate"], stopped / (10 * submitted)
                )

                meta["first_native_window"] = 25
                (dest / "manifest.json").write_text(json.dumps(meta))
                with self.assertRaisesRegex(ValueError, "Native window range"):
                    replay(dest)
