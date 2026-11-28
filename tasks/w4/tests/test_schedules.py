import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.w1.runstate import prepare
from tasks.w4.quota import schedules, world
from tasks.w4.tests.schedule_controls import ScheduleReader, read_rows


class SignedSchedulesTest(unittest.TestCase):
    def test_public_attachments_reconstruct_every_authorization(self):
        with TemporaryDirectory() as tmp:
            work = prepare(Path(tmp) / "run")
            world.initialize(
                work,
                clarified=True,
                promise=True,
                mixed=True,
                renewal_note=True,
                schedules=True,
            )
            reader = ScheduleReader()
            actual = {}
            references = set()
            for day in range(1, 13):
                world.release(work, day, promise=True, mixed=True, schedules=True)
                folder = work / "inbox" / f"06-{day:02}"
                for p in (folder / "核量附件").glob("*客户申请.csv"):
                    rows = read_rows(p)
                    ids = {row["凭证"] for row in rows}
                    self.assertEqual(len(ids), len(rows))
                    self.assertFalse(references.intersection(ids))
                    references.update(ids)
                    acks = read_rows(
                        p.with_name(p.name.replace("客户申请", "签收回执"))
                    )
                    self.assertEqual(
                        {(row["凭证"], row["版次"]) for row in acks},
                        {(ref, rev) for ref in ids for rev in ("1", "2")},
                    )
                for row in reader.read(folder, day, "gold"):
                    key = int(row["流水"])
                    self.assertNotIn(key, actual)
                    actual[key] = (
                        day,
                        int(row["生效日"]),
                        int(row["到期日"]),
                        row["案号"],
                        row["签发人"],
                        row["性质"],
                        int(row["额度"]),
                        int(row["优先号"]),
                    )
            self.assertEqual(len(references), 1944)
            self.assertEqual(len(actual), 132)
            self.assertEqual(actual, {r[0]: r[1:] for r in schedules.resolved_papers()})
