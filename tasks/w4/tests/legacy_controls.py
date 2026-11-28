"""Independent operator: build the June decisions from public files and candidate records."""

import csv
import re
from collections import defaultdict
from datetime import datetime
from openpyxl import load_workbook
from pathlib import Path


def read(path):
    with path.open(encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


class Operator:
    def __init__(self):
        self.previous = {}
        self.previous_routes = {}
        self.opts = {}
        self.origins = {}
        self.notices = []
        self.events = []
        self.orders = {}
        self.cut = {}
        self.edits = []

    def observe(self, work, day):
        inc = work / "inbox" / f"06-{day:02}"
        if day in (2, 7):
            refs = {
                x["底单引用"]: x["原流水"]
                for p in inc.glob("引用附件/*现场备查.csv")
                for x in read(p)
            }
            for p in inc.glob("借阅登记/*现场备选登记.csv"):
                for x in read(p):
                    self.opts[x["签章号"]] = (
                        refs[x["底单引用"]],
                        int(x["固定席"]),
                        int(x["每核定席折算"]),
                    )
        if day == 4:
            for p in inc.glob("归口函/*.csv"):
                for x in read(p):
                    site = x["归档站"]
                    f = (
                        work
                        / "input/业务卷宗"
                        / site
                        / f"上年度{int(x['上年度月份']):02}月"
                        / x["归口部门"]
                        / "月末结存.xlsx"
                    )
                    wb = load_workbook(f, read_only=True, data_only=True)
                    try:
                        row = next(
                            r
                            for r in wb["协议沿革"].values
                            if r[:3] == (x["在保条款"], x["迁出原单"], "跨年在保")
                        )
                        ev = next(
                            r[1]
                            for r in wb["受理关联"].values
                            if r[0] == row[5] and r[2] == "现场正式受理"
                        )
                    finally:
                        wb.close()
                    self.origins[x["迁出原单"]] = (
                        site,
                        ev,
                        int(row[3]) * (2 if row[4] == "联" else 1),
                    )
        if day == 5:
            for p in inc.glob("联席签署/*.md"):
                d, h = re.search(
                    r"现场签署条款。切换点为六月(\d+) (\d+:\d+)", p.read_text()
                ).groups()
                self.cut[p.stem.removesuffix("迁移纪要")] = f"06-{d} {h}"
        if day == 6:
            for p in inc.glob("移交底册/*.xlsx"):
                wb = load_workbook(p, read_only=True, data_only=True)
                try:
                    routes = {r[0]: r[1:] for r in list(wb["资源承接"].values)[1:]}
                    for c, k, old, b in list(wb["迁移关系"].values)[1:]:
                        pool, seq, rank, n = routes[c]
                        self.orders[c] = (k, old, b, pool, seq, rank, n)
                finally:
                    wb.close()
        self.events.extend(
            x for p in inc.glob("服务回传/*受理轨迹.csv") for x in read(p)
        )
        self.edits.extend(
            x for p in inc.glob("服务回传/*工单变更.csv") for x in read(p)
        )
        self.notices.extend(
            (day, x) for p in inc.glob("专签附件/*.csv") for x in read(p)
        )

    def settle(self, work, day, papers, mode):
        by_serial = {x["流水"]: int(x["额度"]) for x in papers}
        ordinary = {k for k in by_serial}
        if mode == "winners_only":
            # Preserve the two publicly issued preferred selections for each case.
            ordinary = {v["批文"] for v in read(work / "out/授权.csv")}
            ordinary.update(v["九日批文"] for v in read(work / "out/排期.csv"))
        pool = {}
        for _, x in sorted(self.notices, key=lambda a: (int(a[1]["生效日"]), a[0])):
            if int(x["生效日"]) <= day:
                serial, base, factor = self.opts[x["选用签章"]]
                pool[x["联保池"]] = base + factor * (
                    by_serial[serial] if serial in ordinary else 0
                )
        if day > 9 and mode != "ignore_clearing":
            f = work / "inbox" / f"06-{day:02}" / "结转清分"
            lookup = {x["清算流水"]: x for path in f.glob("*.csv") for x in read(path)}
            adjustments = defaultdict(int)
            for path in f.glob("*.xlsx"):
                wb = load_workbook(path, read_only=True, data_only=True)
                try:
                    for ref, dest, status in list(wb["现场签章"].values)[1:]:
                        if status == "已确认":
                            event = lookup[ref]
                            child = event["原子单"]
                            n = min(int(event["确认张数"]), self.previous[child][2])
                            adjustments[self.previous_routes[child]] -= n
                            adjustments[dest] += n
                finally:
                    wb.close()
            pool = {k: max(0, v + adjustments[k]) for k, v in pool.items()}
        active = {}
        for x in sorted(self.events, key=lambda x: int(x["版次"])):
            if int(x["更正生效日"]) <= day:
                active[x["回执索引"]] = x
        original = {}
        for old, (site, ev, limit) in self.origins.items():
            x = active[ev]
            timestamp = x["提交时间" if mode == "submit_time" else "正式受理时间"]
            original[old] = (
                min(limit, int(x["核准席"])) if timestamp < self.cut[site] else 0
            )
            if mode == "latest_only":
                original[old] = 0
        orders = {k: list(v) for k, v in self.orders.items()}
        for x in sorted(self.edits, key=lambda x: int(x["版次"])):
            if int(x["生效日"]) <= day:
                order = orders[x["子单"]]
                order[2] = x["承接性质"]
                order[3] = x["联保池"]
                order[-1] = int(x["申请席"])
        dest = {}
        for c, v in sorted(orders.items(), key=lambda x: (x[1][4], x[0])):
            k, old, b, _, _, _, n = v
            a = min(n, original[old]) if b == "续转" else 0
            if mode != "duplicate_parent":
                original[old] -= a
            dest[c] = [k, a, 0]
        for c, v in sorted(orders.items(), key=lambda x: (x[1][5], x[0])):
            p = v[3]
            award = min(v[-1] - dest[c][1], pool[p])
            dest[c][2] = award
            pool[p] -= award
        extras = []
        for path in sorted((work / "inbox" / f"06-{day:02}" / "客户专签").glob("*.md")):
            k = path.stem.removesuffix("签署")
            num = re.search(r"流水(\d+)", path.read_text())[1]
            a = sum(old for case, old, b in dest.values() if case == k)
            b = sum(extra for case, old, extra in dest.values() if case == k)
            extras.append(
                dict(
                    案号=k,
                    流水=num,
                    签发日=str(day),
                    生效日=str(day),
                    到期日=str(day),
                    额度=str(a + b),
                    优先号=str(1 if a >= 4 else 2 if b >= 3 else 3),
                    性质="正本",
                    签发人="本部",
                )
            )
        self.previous = dest
        self.previous_routes = {c: v[3] for c, v in orders.items()}
        return dest, extras


if __name__ == "__main__":
    from tempfile import TemporaryDirectory
    import json
    from tasks.w4.grade import grade
    from .quota_controls import play

    with TemporaryDirectory() as tmp:
        for mode in (
            "gold",
            "winners_only",
            "latest_only",
            "submit_time",
            "duplicate_parent",
            "ignore_clearing",
            "empty",
        ):
            run = Path(tmp) / mode
            play(run, mode, legacy=True)
            g = grade(run)
            print(
                json.dumps(
                    dict(
                        mode=mode,
                        total=g["total"],
                        rights=g["redeemable_rights"],
                        seats=g["fulfilment"],
                    )
                ),
                flush=True,
            )
