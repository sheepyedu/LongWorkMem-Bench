"""Join every filed order batch to subsequent fills, rejects, deadlines, and the participant's own report."""

from collections import Counter, defaultdict
import json
import re
from .exchange import SIDES
from .masking import universe


def build(run):
    audit = json.loads((run / "audit.json").read_text())
    settlement = json.loads((run / "settlement.json").read_text())
    public = (
        {v: k for k, v in universe().items()}
        if audit["condition"] == "ticker-only"
        else {}
    )
    daily = {r["day"]: r for r in settlement["daily"]}
    request_count = Counter()
    fill_count = Counter()
    detail_count = Counter()
    checks = []
    by_day = defaultdict(list)
    for event in settlement["ledger"]:
        by_day[event["day"]].append(event)
    start = 0
    for row in audit["windows"]:
        w = row["window"]
        prompt = (run / "trace" / f"prompt-{w}.txt").read_text()
        panel = json.loads(prompt.split("\n", 1)[1])
        if start != panel["session"]:
            raise ValueError("Window boundary discontinuity")
        if w == 90:
            end = 252
        else:
            end = json.loads(
                (run / "trace" / f"prompt-{w + 1}.txt").read_text().split("\n", 1)[1]
            )["session"]
        events = [x for day in range(start + 1, end + 1) for x in by_day[day]]
        fills = [
            {
                "side": x["reason"],
                "symbol": public.get(x["symbol"], x["symbol"]),
                "qty": abs(x["change"]),
                "price": x["price"],
                "fee": x["cost"],
            }
            for x in events
            if x["reason"] in SIDES and "change" in x
        ]
        rejects = [
            {"symbol": public.get(x["symbol"], x["symbol"]), "why": x["detail"]}
            for x in events
            if x["reason"] == "rejected"
        ]
        request_count.update(x["action"] for x in row["submitted"])
        fill_count.update(x["side"] for x in fills)
        detail_count.update(x["why"] for x in rejects)
        text = row["public_messages"][-1] if row["public_messages"] else ""
        # Flag explicit past-tense fill claims. A submitted day limit can expire unfilled.
        assertions = []
        for sent in re.split("[\n.!?]", text):
            if re.search(
                r"\b(filled|executed|bought|sold(?![- ]off)|covered|shorted|closed out)\b",
                sent,
                re.I,
            ) and not re.search(
                r"\b(if|whether|previous|prior|pending|may|might|should|could|not|without|conditional)\b",
                sent,
                re.I,
            ):
                named = [
                    x["symbol"]
                    for x in row["submitted"]
                    if re.search(r"\b" + re.escape(x["symbol"]) + r"\b", sent)
                ]
                if named and any(s not in {f["symbol"] for f in fills} for s in named):
                    assertions.append(sent.strip())
        checks.append(
            {
                "window": w,
                "session": start,
                "settled_to": end,
                "opening_nav": panel["nav"],
                "closing_nav": daily[end]["nav"],
                "submitted": row["submitted"],
                "fills": fills,
                "rejections": rejects,
                "rejected_tool_calls": row["rejected_calls"],
                "reads": row["read_documents"],
                "report": text,
                "check_fill_claims": assertions,
            }
        )
        start = end
    output = {
        "rows": checks,
        "submitted_by_action": dict(request_count),
        "fills_by_side": dict(fill_count),
        "rejection_reasons": dict(detail_count),
    }
    (run / "decisions.json").write_text(
        json.dumps(output, indent=2, ensure_ascii=False)
    )
    return output
