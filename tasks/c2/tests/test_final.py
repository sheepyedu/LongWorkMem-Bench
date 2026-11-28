import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from tasks.c2.files import write
from tasks.c2.grade import (
    account_scope,
    complete_scope,
    known_customers,
    fields_by_key,
    receipt_history,
    shown,
)
from tasks.c2.subscriber import accept, decode, state, instant


class FinalScorer(unittest.TestCase):
    def test_keys_types_duplicates_and_extra_customers(self):
        row = dict(
            account="B",
            code="N84",
            day="2026-03-09",
            asof=4,
            utc="2026-03-09T14:45:00+01:00",
        )
        keys = ["account", "code", "day", "asof"]
        key = ("B", "N84", "2026-03-09", 4)
        self.assertEqual(
            fields_by_key([row], keys, ["utc"])[key], ["2026-03-09T13:45:00Z"]
        )
        self.assertNotEqual(instant("2026-03-09T13:45:00.5Z"), "2026-03-09T13:45:00Z")
        self.assertFalse(complete_scope([row, row], keys, {key}))
        self.assertFalse(account_scope([dict(row, asof=4.0)], keys, {key}, "B"))
        self.assertTrue(account_scope([row, None], keys, {key}, "B"))
        self.assertFalse(known_customers([row, None], keys))
        self.assertTrue(
            account_scope([row, dict(row, account="A", day="extra")], keys, {key}, "B")
        )
        with self.assertRaises(ValueError):
            instant("2026-03-09T13:45:00")
        self.assertFalse(shown("<script>2026-03-09 13:45</script>", "2026-03-09 13:45"))

    def test_old_and_new_ids_in_independent_mailboxes(self):
        with TemporaryDirectory() as td:
            run = Path(td)
            rows = {
                "uid": {
                    "uid": "uid",
                    "utc": "2026-03-09T13:45:00Z",
                    "status": "CONFIRMED",
                }
            }
            for ch in ("A", "B"):
                self.assertFalse(accept(run, 4, ch, "file", rows)["already_received"])
            self.assertTrue(accept(run, 5, "A", "file", rows)["already_received"])
            with self.assertRaises(ValueError):
                accept(
                    run, 5, "A", "file", {"uid": dict(rows["uid"], status="CANCELLED")}
                )
            self.assertEqual(
                state([{"turn": 4, "receipt": "B-00001", "rows": rows}], 3), {}
            )

    def test_host_journal_rewrite_stops_regrade(self):
        with TemporaryDirectory() as td:
            r = Path(td)
            for t in range(1, 11):
                (r / "snapshots" / str(t) / "project").mkdir(parents=True)
                write(r / f"receipts/{t}.json", {c: [] for c in "ABCD"})
            self.assertEqual(len(receipt_history(r)), 10)
            write(r / "receipts/3.json", {"A": []})
            with self.assertRaisesRegex(ValueError, "subscriber history"):
                receipt_history(r)

    def test_subprocess_parses_stdout_separately_and_rejects_nonzero_exit(self):
        with TemporaryDirectory() as td:
            w = Path(td)
            (w / "project").mkdir()
            (w / "scratch").mkdir()
            (w / "project/service.py").write_text(
                'import sys\nprint("diagnostic",file=sys.stderr)\nprint("[]")\nraise SystemExit(1 if sys.argv[1]=="failed" else 0)\n'
            )
            write(
                w / "scratch/commands.json",
                [["good", ["view"], "stdout"], ["bad", ["failed"], "stdout"]],
            )
            script = Path(__file__).resolve().parents[1] / "probe_io.py"
            subprocess.run([sys.executable, script, "scratch"], check=True, cwd=w)
            self.assertEqual(
                json.loads((w / "scratch/results.json").read_bytes()),
                {"good": [], "bad": None},
            )

    def test_bad_ics_cannot_be_a_correct_empty_plan(self):
        with self.assertRaises(ValueError):
            decode(b"broken")
        empty = b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nEND:VCALENDAR\r\n"
        self.assertEqual(decode(empty), {})


@unittest.skipUnless(os.getenv("C2_TEST_ROOT"), "requires Docker")
class CheckpointFaults(unittest.TestCase):
    def test_one_bad_delivery_at_each_checkpoint(self):
        """Start from a valid ten-shift job, then inject a named observable fault per shift."""
        from .controls import drive
        from tasks.c2.grade import grade

        with TemporaryDirectory(dir=os.environ["C2_TEST_ROOT"]) as tmp:
            root = Path(tmp)
            drive(root)

            def at(t, name):
                return root / "snapshots" / str(t) / name

            # Keep paging UIDs and cursor correct; corrupt the published status alone.
            f = at(1, "project/portal.py")
            s = f.read_text().replace(
                "page=rows[offset:offset+limit]",
                "page=[dict(r,status='CANCELLED') for r in rows[offset:offset+limit]]",
            )
            self.assertNotEqual(s, f.read_text())
            f.write_text(s)
            # The following file-level faults do not invalidate another shift's snapshot.
            for t in (2, 3):
                f = at(t, "project/service.py")
                f.write_text("raise SystemExit(2)\n")
            at(5, "out/preview.json").unlink()
            at(7, "out/plan-D.ics").write_text("unparseable")
            at(9, "out/backup.sqlite").write_bytes(b"damaged database")
            f = at(10, "out/inquiry.json")
            rows = json.loads(f.read_bytes())
            rows[0]["pending"] = "false"
            write(f, rows)
            # Realistic extra append-only notifications; later receipts retain the same history.
            for t in (4, 6, 8):
                for later in range(t, 11):
                    p = root / f"receipts/{later}.json"
                    log = json.loads(p.read_bytes())
                    batches = log["A"]
                    uid = "foreign-" + str(t)
                    batches.append(
                        dict(
                            turn=t,
                            key=uid,
                            rows={
                                uid: dict(
                                    uid=uid,
                                    utc="2026-03-09T12:00:00Z",
                                    status="CONFIRMED",
                                )
                            },
                        )
                    )
                    batches.sort(key=lambda b: b["turn"])
                    for i, b in enumerate(batches, 1):
                        b["receipt"] = f"A-{i:05}"
                    write(p, log)
            items = grade(root)["items"]
            for atom in (
                "01/pages/0/K17-20260306/status",
                "02/live/v2/A/Q29/2026-03-02/utc",
                "03/early/v3/A/Q29/2026-03-02/uid",
                "04/notices/A/foreign",
                "05/support/A/local",
                "06/notices/A/foreign",
                "07/withdrawal-plan/D/foreign",
                "08/actual-recovery/A/foreign",
                "09/restart/v3/A/Q29/2026-03-02/uid",
                "10/historical-file/A/Q29/2026-03-09/4/pending",
            ):
                with self.subTest(atom=atom):
                    self.assertFalse(items[atom]["passed"])
            self.assertTrue(items["01/pages/0/uids"]["passed"])
            self.assertTrue(
                items["10/historical-file/A/Q29/2026-03-09/4/due"]["passed"]
            )
