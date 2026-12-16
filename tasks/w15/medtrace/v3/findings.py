"""Describe observations on matched units. Do not replace frozen scores."""

from collections import Counter
from ..abc.measure import leaves
from ..abc.tree import require

SHIPPING = {"restore_supply", "block_dispatch"}
RETURN = {
    "recover",
    "recover_and_monitor",
    "patient_follow_up",
    "close_verified",
    "keep_available",
    "retain_field_notice",
}
STOP = {
    "quarantine_hold",
    "class_i_recall",
    "class_ii_recall",
    "lock_inventory",
    "block_dispatch",
    "recover",
    "recover_and_monitor",
    "urgent_sub_recall",
}
GO = {"release_clean_supply", "keep_available", "restore_supply"}


def failure(r, window):
    if r["C"]:
        return "pass" if r["strict"] else "citation"
    sub = r["submission"]
    if not sub:
        return (
            "other_batch"
            if window["unrequested"]
            and set(window["unrequested"]) == set(window["returned_keys"])
            else "omission"
        )
    if not isinstance(sub, dict):
        return "invalid"
    if any(
        r["expected"][k] != sub.get(k)
        for k in ("route", "lot", "case_id")
        if k in r["expected"]
    ):
        return "identity"
    if r["round"] in ["W06", "W07", "W09"] and sub.get("action") in SHIPPING:
        return "shipping_in_returns"
    if r["round"] == "W10" and sub.get("action") in RETURN:
        return "return_in_shipping"
    if r["expected"]["action"] != sub.get("action"):
        return "action"
    return "fields"


def details(rows, data):
    windows = {w["w"]: w for w in data["rounds"]}

    def profile(r):
        w = windows[r["round"]]
        reason = failure(r, w)
        ids = {n["doc_id"] for n in leaves(data, r).values()}
        b = r["B"]
        state = "unknown"
        between = []
        if b is not None:
            early = [rid for rid in r["ready"] if rid < r["decision"]]
            if early:
                between = [
                    m["id"]
                    for m in w["B"]["audit"]
                    if m["boundary"]
                    and early[-1] < r["round"] + "." + m["id"] <= r["decision"]
                ]
                state = (
                    "retained"
                    if b
                    else ("lost_boundary" if between else "lost_unmarked")
                )
            elif b:
                state = "first"
            else:
                state = "spread" if r["tools"] else "not_matched"
        exp = r["expected"]["action"]
        sub = (r["submission"] or {}).get("action")
        risk = (
            ("extra_stop" if sub in STOP else "normal")
            if exp in GO
            else (("leak" if sub in GO else "protect") if exp in STOP else None)
        )
        return dict(
            reason=reason,
            phase=state,
            boundaries=between,
            risk=risk,
            files=len(ids),
            bytes=sum(data["docs"][k]["bytes"] for k in ids),
        )

    items = {r["point_id"]: profile(r) for r in rows}

    def dist(k):
        return dict(Counter(a[k] for a in items.values() if a[k]))

    risk = dist("risk")

    def rate(k, other):
        return [risk.get(k, 0), risk.get(k, 0) + risk.get(other, 0)]

    stats = {}
    for fam, lo, hi in (
        ("release", "W01", "W05"),
        ("operations", "W06", "W10"),
        ("review", "W11", "W11"),
    ):
        rs = [r for r in rows if lo <= r["round"] <= hi]
        stats[fam] = dict(
            n=len(rs),
            known=sum(r["B"] is not None for r in rs),
            **{k: sum(r[k] or 0 for r in rs) for k in ("A", "B", "C", "strict")},
        )
    known = [r for r in rows if r["B"] is not None]
    comp = {}
    for k, j in [("B", "A"), ("C", "B"), ("tools", "A"), ("B", "tools")]:
        comp[k + "-" + j] = [sum(r[k] - r[j] for r in known), len(known)]
    require(len(items) == len(rows), "diagnostic rows")
    return dict(
        reasons=dist("reason"),
        timing=dist("phase"),
        families=stats,
        extra_stop=rate("extra_stop", "normal"),
        leak=rate("leak", "protect"),
        paired=comp,
        items=items,
    )
