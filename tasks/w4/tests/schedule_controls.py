"""An operator reads only public schedules, receipts, and the current day's minutes."""

import csv
import json
import re
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from .bulletin_controls import BulletinReader


def read_rows(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


class ScheduleReader(BulletinReader):
    def __init__(self):
        super().__init__()
        self.agreements = defaultdict(list)
        self.balances = {}

    def read(self, folder, day, mode):
        for path in (folder / "服务协议").glob("*.csv"):
            for row in read_rows(path):
                if mode == "old_agreements" and day > 1:
                    continue
                key = (row["案号"], row["业务"], row["服务档"])
                self.agreements[key].append((int(row["启用日"]), row["优先号"]))
        totals = defaultdict(int)
        for path in (folder / "核量附件").glob("*客户申请.csv"):
            versions = defaultdict(list)
            for row in read_rows(
                path.with_name(path.name.replace("客户申请", "签收回执"))
            ):
                versions[row["凭证"]].append((int(row["版次"]), row["状态"]))
            for row in read_rows(path):
                sheet = row["核量单"]
                states = versions[row["凭证"]]
                selected = min(states) if mode == "first_receipt" else max(states)
                delta = int(row["席数"]) if row["方向"] == "增订" else -int(row["席数"])
                totals[sheet] += (
                    delta if selected[1] == "已签收" or mode == "all_requests" else 0
                )
        self.balances.update({s: str(max(0, qty)) for s, qty in totals.items()})
        return super().read(folder, day, mode)

    def terms(self, line, parent, case, day, mode):
        desk = "接驳预约" if mode == "wrong_desk" else "现场预约"
        level = re.search("服务档【(.+?)】", line)[1]
        dates = self.agreements[(case, desk, level)]
        rank = max(row for row in dates if row[0] <= day)[1]
        seats = (
            self.seats[parent[1]]
            if parent
            else self.balances[re.search(r"凭核量单(HS-[0-9A-F]+)", line)[1]]
        )
        return seats, rank


if __name__ == "__main__":
    from .quota_controls import play
    from tasks.w4.grade import grade

    with TemporaryDirectory() as tmp:
        for mode in (
            "gold",
            "all_requests",
            "first_receipt",
            "old_agreements",
            "wrong_desk",
            "skip_references",
            "empty",
        ):
            p = Path(tmp) / mode
            play(p, mode, schedules=True)
            g = grade(p)
            print(
                json.dumps(dict(mode=mode, total=g["total"], **g["fulfilment"])),
                flush=True,
            )
