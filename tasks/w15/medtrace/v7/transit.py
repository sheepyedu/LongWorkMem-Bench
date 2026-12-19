"""Warehouse excursions apply to the specific movement, never to the entire production lot."""

from random import Random
from ..v6.mutual import sheet, rows
from ..v6.facts import route, code, inspection
from ..abc.tree import require
from .network import HOT

NOTE = """Quality call | return bays

We have one more problem with stock we thought was safe. Several receiving bays have gone in and out of environmental control. This signed direction takes precedence over ordinary clean and cosmetic dispositions for returns and re-entry (W06, W07 and W09). It covers those transfers alone. Laboratory review and restoration use separate stock. The original plant finding still stands, including for the witness sample kept at the plant.

If the batch already requires recovery or monitoring, proceed under that rule. Otherwise use the handheld log on the effective carrier transfer to locate its bay. Start with the signed W06 inspection for that bay and apply signed directions through the service shift, in effective order. Red means exposure, green means cleared for that period, carry leaves the preceding assessment in force. Draft instructions have no effect. The inspection record for each shift is complete.

Treat an exposed movement exactly like an affected return, even if the original issue was only cosmetic. Reconcile stock and implantation in the normal way. Do not retroactively cancel this posting when another job gets a green report. For an unexposed movement continue with its ordinary disposition. Later examinations go back to that movement's date. Only a qualifying actual posting commits a reserve as usual.
"""


def register(index, d):
    rng = Random(9246)
    bays = "Birch Stone Rim Dock Field Point Falls Grove Vale Yard Reed Fern".split()
    docs = {"direction": ("Receiving/Call notes.md", NOTE, 5)}
    for t in range(6, 10):
        lines = [["bay", "effective", "decision", "status"]]
        for j, x in enumerate(rng.sample(bays, len(bays))):
            state = (["red", "green"] if t == 6 else ["carry", "red", "green"])[
                j % (2 if t == 6 else 3)
            ]
            lines.extend(
                [[x, t, state, "signed"], [x, t, rng.choice(["green", "red"]), "draft"]]
            )
        head = lines.pop(0)
        rng.shuffle(lines)
        docs["visit" + str(t)] = (
            f"Receiving/Meeting {t}.csv",
            sheet([head, *lines]),
            t,
        )
        if t == 8:
            continue
        logs = sorted(
            code(route(d, c)[2], "LG")
            for c in index["long"]["cases"]
            if c["round"] == t
        )
        require(len(set(logs)) == 12, "bay visits")
        docs["bay" + str(t)] = (
            f"Receiving/Transfer list {t}.csv",
            sheet([["handheld", "bay"], *zip(logs, rng.sample(bays, len(bays)))]),
            t,
        )
    return docs


def status(docs, t, log):
    bay = next(x["bay"] for x in rows(docs["bay" + str(t)][1]) if x["handheld"] == log)
    path = [("bay" + str(t), log + ",")]
    for k in range(t, 5, -1):
        hit = [
            x
            for x in rows(docs["visit" + str(k)][1])
            if x["bay"] == bay and x["status"] == "signed"
        ]
        require(len(hit) == 1 and int(hit[0]["effective"]) == k, "inspection sheet")
        path.append(("visit" + str(k), ",".join(hit[0].values())))
        state = hit[0]["decision"]
        if state != "carry":
            require(state in {"red", "green"}, "assessment")
            return int(state == "red"), path
    raise ValueError("missing W06")


def apply(p, docs, d, case, nodes, group, row, leaf, roles):
    u = case["round"]
    if u not in (6, 7, 9) or p["facts"]["finding"] in HOT:
        return
    lot, tr, carrier, *_ = route(d, case)
    log = code(carrier, "LG")
    exposed, parts = status(docs, u, log)
    link = [
        k
        for k in nodes[p["original_root"]]["children"]
        if roles.get(nodes[k].get("doc_id")) in case["roles"]["transport"]
    ]
    require(
        len(link) == 1
        and all(x in " ".join(nodes[link[0]]["facts"]) for x in (tr, log)),
        "carrier binding",
    )
    group(
        p,
        "transit",
        dict(excursion=exposed),
        [*link, leaf("direction"), *[row(*r) for r in parts]],
    )
    if not exposed:
        return
    extra = inspection(d, case, None, {}, {lot: "positive"})
    need = set(case["roles"]["inventory"] + case["roles"]["verification"])
    links = [
        k
        for k in nodes[p["original_root"]]["children"]
        if roles.get(nodes[k].get("doc_id")) in need
    ]
    require(len(links) == len(need), "stock")
    group(p, "stock", {k: extra[k] for k in ("balance", "implanted")}, links)
    if p["object"].startswith("RCN-"):
        p["kind"] = "action"
