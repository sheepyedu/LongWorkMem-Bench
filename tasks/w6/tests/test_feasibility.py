"""Full-credit witness independent of the private answer constructor."""

import csv
import re
import unittest
from collections import Counter
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from tasks.w1.mail import act
from tasks.w6.desk import DAYS, MAILBOX, form, write_csv
from tasks.w6.grade import grade
from tasks.w6.run import advance, seal, start


def read_table(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def finish_handover(work, target, headers):
    inbox = work / "inbox"
    bank = []
    for day in ("04", "11"):
        bank.append(
            {
                (r["project"], r["account"]): Decimal(r["posted_usd"])
                for r in read_table(inbox / day / "Cashier posting advice.csv")
            }
        )
    remaining = Counter()
    for row in read_table(inbox / "02/exports/Quality quarantine.csv"):
        remaining[row["project"]] += int(row["held"])
    for row in read_table(inbox / "10/exports/Released quarantine.csv"):
        remaining[row["project"]] -= int(row["released"])
    publications = {}
    for path in (inbox / "12/Annual publication clearance").glob("*.txt"):
        text = path.read_text()
        project = re.search(r"^Project: (.+)$", text, re.M)[1]
        publications[project] = re.search(r"Publication (\S+) has been cleared", text)[
            1
        ]
    eps = read_table(work / "out/earnings.csv")[0]["adjusted_eps"]
    values = []
    for row in read_table(work / "out/corrections.csv"):
        project = row["project"]
        key = (project, row["beneficiary"])
        original = bank[0][key]
        values.append(
            [
                project,
                original,
                original + bank[1][key],
                remaining[project],
                row["release_ref"],
                publications[project],
                eps,
            ]
        )
    write_csv(target, headers, values)


class Feasibility(unittest.TestCase):
    def test_participant_filings_and_receipt_based_handover(self):
        bundle = (
            Path(__file__).resolve().parents[3] / "docs/results/w6/frozen-filings.zip"
        )
        with TemporaryDirectory() as tmp, ZipFile(bundle) as archive:
            run = Path(tmp) / "control"
            meta = start(run, "archived participant workpaper control")
            for day in DAYS:
                advance(run, day)
                filename, headers = form(day)
                target = run / "work/out" / filename
                if day == 12:
                    finish_handover(run / "work", target, headers)
                else:
                    # Simulate timely pickup of the two historically late workpapers.
                    pickup = {1: 2, 5: 6}.get(day, day)
                    target.write_bytes(archive.read(f"snapshots/{pickup}/{filename}"))
                if day in MAILBOX:
                    act(
                        run,
                        day,
                        "deliver",
                        MAILBOX[day] + "@office.test",
                        "out/" + filename,
                        "Authorized filing",
                        rounds=DAYS,
                    )
                seal(run, meta, day, 0)
            report = grade(run)
            self.assertEqual(report["score"], 100)
            self.assertFalse(report["parser_diagnostics"])
            self.assertFalse(report["distribution_adjustments"])
