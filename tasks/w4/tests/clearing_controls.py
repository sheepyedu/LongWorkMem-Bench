"""Reference operator reads dated seals, authority books and actual prebooking replies."""

from collections import defaultdict
import re
from openpyxl import load_workbook
from .legacy_controls import read


def sheets(path):
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        data = {}
        for ws in wb:
            rows = iter(ws.values)
            cols = next(rows)
            data[ws.title] = [dict(zip(cols, row)) for row in rows]
        return data
    finally:
        wb.close()


class ClearingOperator:
    def __init__(self):
        self.index = {}
        self.warrants = {}
        self.terms = {}
        self.accounts = defaultdict(list)
        self.approvals = []

    def observe(self, work, day):
        inc = work / "inbox" / f"06-{day:02}"
        for p in inc.glob("业务编目/*.csv"):
            self.index.update({x["债权索引"]: (x["子单"], x["票类"]) for x in read(p)})
        for p in inc.glob("借阅法务/*.xlsx"):
            s = sheets(p)
            forms = {x["签章号"]: x for x in s["核算批注"]}
            for w in s["受让约定"]:
                ref = w["签章号"]
                self.warrants[ref] = {**w, **forms[ref]}
        for p in inc.glob("借阅法务/*.md"):
            for l in p.read_text().splitlines():
                ref, c, kind, anchor, src, pay, floor, den = re.fullmatch(
                    r"(\S+) 办理 (\S+) 的(旧约|承继)。锚定六月(\d+)日；款源认(办理日|锚定日)，直付认(办理日|锚定日)。免保(\d+)席，超额每(\d+)席为一组，不足一组亦计。",
                    l,
                ).groups()
                self.terms[c, kind] = (ref, int(anchor), src, pay, int(floor), int(den))
        for p in inc.glob("资金工作底稿/*.xlsx"):
            for a in sheets(p)["已签账户"]:
                self.accounts[a["委托流水"], a["户别"]].append(
                    (a["启用日"], a["签发日"], a["账袋"])
                )
        approvals = {
            x["来函号"]: x
            for p in inc.glob("对手方会签/*.xlsx")
            for x in sheets(p)["现场复核"]
        }
        for p in inc.glob("合同流转/*.csv"):
            self.approvals.extend(
                dict(
                    x,
                    **{
                        k: v for k, v in approvals[x["来函号"]].items() if k != "来函号"
                    },
                )
                for x in read(p)
            )

    def execute(self, day, base, mode):
        current = {
            (c, kind): v[i]
            for c, v in base.items()
            for i, kind in enumerate(("旧约", "承继"), 1)
        }
        permit = {}
        for a in sorted(self.approvals, key=lambda a: int(a["签发日"])):
            if int(a["生效日"]) <= day:
                permit[a["签章号"]] = a["实许数"] if a["处分状态"] == "确认" else 0
        for window in ("甲", "乙"):
            opening = current.copy()
            consumed = defaultdict(int)
            for ref, w in sorted(
                self.warrants.items(), key=lambda kv: (kv[1]["顺序"], kv[0])
            ):
                if w["场次"] != window or mode == "skip_assignment":
                    continue
                source = self.index[w["原债权索引"]]
                dest = self.index[w["受让索引"]]
                net = max(0, opening[source] - w["自留席"])
                qty = max(
                    0,
                    min(
                        net * w["换算分子"] // w["换算分母"],
                        w["单笔上限"],
                        net - consumed[source],
                        permit.get(ref, 0),
                    ),
                )
                consumed[source] += qty
                current[source] -= qty
                current[dest] += qty
        rows = []
        totals = defaultdict(lambda: [0, 0])
        for (c, kind), qty in current.items():
            ref, anchor, sd, pd, floor, den = self.terms[c, kind]
            ac = []
            for role, cut in (
                ("款源", day if sd == "办理日" else anchor),
                ("直付", day if pd == "办理日" else anchor),
                ("保全", day),
            ):
                ac.append(
                    max(
                        a
                        for a in self.accounts[ref, role]
                        if a[0] <= (day if mode == "latest_account" else cut)
                    )[2]
                )
            hold = (max(0, qty - floor) + den - 1) // den
            cash = qty - hold
            rows.append((c, kind, ac[0], ac[1], cash, ac[2], hold))
            totals[base[c][0]][kind == "承继"] += cash
        return rows, totals


if __name__ == "__main__":
    import json
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from tasks.w4.grade import grade
    from .quota_controls import play

    with TemporaryDirectory() as tmp:
        for mode in (
            "gold",
            "ignore_opening",
            "skip_assignment",
            "skip_confirmation",
            "latest_account",
            "empty",
        ):
            p = Path(tmp) / mode
            play(p, mode, clearing=True)
            score = grade(p)
            print(
                json.dumps(
                    dict(
                        mode=mode,
                        total=score["total"],
                        rights=score["redeemable_rights"],
                        seats=score["fulfilment"],
                    )
                ),
                flush=True,
            )
