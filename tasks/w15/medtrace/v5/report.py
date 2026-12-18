"""Publish a local, self-contained review of sealed run data."""

import sys
from collections import Counter
from pathlib import Path
from ..common import read_json, write_atomic, encode
from ..abc.release import clean
from ..abc.tree import require
from ..v4.metrics import intervention
from .review import review, load


def intervention_summary(rows, cf):
    names = {"CF1": "缺证三臂", "CF2": "证据齐备后重做", "citation": "只修引用"}
    labels = {
        "repeat": "原样",
        "placebo": "无关",
        "restore": "补回",
        "judge": "单问",
        "execution": "固定意图",
        "citation": "严格恢复",
    }
    summary = []
    for k, name in names.items():
        group = [cf[r["point_id"]] for r in rows if intervention(r) == k]
        valid = [x for x in group if not x.get("excluded")]
        success = Counter()
        attempt = Counter()
        for x in valid:
            for a, y in x["outcomes"].items():
                attempt[a] += 1
                success[a] += y["strict" if k == "citation" else "C"]
        summary.append(
            dict(
                name=name,
                n=len(valid),
                skip=len(group) - len(valid),
                rate="、".join(
                    labels[a] + " " + str(success[a]) + "/" + str(attempt[a])
                    for a in labels
                    if attempt[a]
                )
                or "不适用",
                denominators=attempt,
                success=success,
                reasons=Counter(x["excluded"] for x in group if x.get("excluded")),
            )
        )
    levels = []
    for value in (0, 1):
        group = [
            cf[r["point_id"]]
            for r in rows
            if intervention(r) == "CF1" and r["A"] == value
        ]
        valid = [x for x in group if not x.get("excluded")]
        state = dict(A=value, eligible=len(group), valid=len(valid))
        for key in ("restore", "placebo", "repeat"):
            state[key] = sum(x["outcomes"][key]["C"] for x in valid)
        for control in ("repeat", "placebo"):
            state[control + "_gains"] = sum(
                x["outcomes"]["restore"]["C"] > x["outcomes"][control]["C"]
                for x in valid
            )
            state[control + "_losses"] = sum(
                x["outcomes"]["restore"]["C"] < x["outcomes"][control]["C"]
                for x in valid
            )
        levels.append(state)
    summary[0]["layers"] = levels
    return summary


def render(root, previous):
    runs = []
    totals = {}
    for k in ["run1", "run2"]:
        tr, rows = load(root, k)
        require(len(tr["rounds"]) == 11 and len(rows) == 130, "incomplete")
        cf = read_json(root / (k + "-interventions.json"))
        prior = read_json(previous / "summary.json")[k]
        analysis = review(tr, rows)
        rescue = intervention_summary(rows, cf)
        s = tr["summary"]
        finding = f"原规则下能办对 {s['legacy'][0]} 件，含新义务后完整通过 {s['C'][0]} 件。结算金额有 {s['pool'][1] - s['pool'][0]} 笔不符或漏报。"
        if k == "run1":
            finding += " 运营五班的 19 笔失分都选错了动作，其中 13 笔把本应保留的库存改为追回或追回并跟踪。"
        else:
            finding += " 运营五班的 12 笔失分都有交付数量错误。11 笔在退回或重新入库时另填了发运量，动作本身正确。"
        runs.append(
            dict(
                trace=tr,
                rows=rows,
                review=analysis,
                cf=cf,
                prior=prior,
                rescue=rescue,
                finding=finding,
            )
        )
        totals[k] = dict(
            **analysis,
            interventions=rescue,
            prior={field: prior[field] for field in ["A", "B", "known", "C", "strict"]},
        )
    write_atomic(root / "summary.json", clean(encode(totals)))
    html = Path(__file__).with_suffix(".html").read_text()
    body = encode(dict(runs=runs)).decode().replace("<", "\\u003c")
    write_atomic(root / "report.html", clean(html.replace("__DATA__", body).encode()))


if __name__ == "__main__":
    render(Path(sys.argv[1]), Path("../../rollout/w15-v4-1017"))
