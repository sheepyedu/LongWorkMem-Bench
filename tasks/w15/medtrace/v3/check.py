"""An independent read-back of transactions from visible clerk records."""

from collections import Counter
import re
from .desk import v1, build, archive, validate, WINDOWS, require
from ..common import encode, digest
from ..abc.measure import score, leaves, action
from ..abc.tree import evaluate


def one(seq):
    seq = list(seq)
    require(len(seq) == 1, str(seq)[:220])
    return seq[0]


def code(s, k):
    return one(re.findall(r"\b" + k + r"-[A-F0-9]{9}\b", s))


def route(d, case):
    ticket = d[case["queue_key"]]
    day = int(one(re.findall(r"\bday (\d+)", ticket, re.I)))
    approval = code(ticket, "AP")
    auth = one(
        x
        for x in d[one(case["roles"]["authority"])].split("\n\n")
        if approval in x and "SL-" in x
    )
    early, late = map(int, re.findall(r"\b\d{2}\b", auth))
    require(early <= day <= late, "inactive authority")
    enroll, seal = code(auth, "EN"), code(auth, "SL")

    def row(role, token):
        return one(s for s in d[one(case["roles"][role])].splitlines() if token in s)

    intake = row("intake", enroll)
    require(code(ticket, "IN") in intake and seal in intake, "registration")
    transfer = code(intake, "TR")
    carrier = row("transport", transfer)
    require(seal in carrier and code(intake, "LG") in carrier, "carrier")
    plant = row("plant", code(carrier, "PL"))
    require(code(intake, "LG") in plant, "log")
    lot = one(re.findall(r"LOT-\d\d", plant))
    return lot, transfer, carrier, plant, code(intake, "RC")


def resolve(d, c, earlier, history):
    lot, transfer, carrier, plant, facility = route(d, c)
    roles = c["roles"]
    affected = v1.recall_tier(lot) in ("class_i_recall", "class_ii_recall")
    notice = lot in v1.FSN

    def doc(k):
        return d[one(roles[k])]

    rec = mon = ship = 0
    if "assurance" in roles:
        row = one(s for s in doc("assurance").splitlines() if code(plant, "QC") in s)
        qualified = (
            code(carrier, "SP") in row
            and ",satisfactory,yes,independent original," in row
        )
    if c["round"] == 8:
        act = (
            "lock_inventory"
            if affected or not qualified
            else "retain_field_notice"
            if notice
            else "keep_available"
        )
    else:
        account = code(carrier, "ST")
        ledger = one(s for s in doc("inventory").splitlines() if account in s)
        sent, received, destroyed, implanted = map(
            int, re.findall(r" (\d+) ·", ledger)[:4]
        )
        fix = doc("verification")
        require(account in fix and code(carrier, "LG") in fix, "correction link")
        delta = re.search(r"shows (\d+) more", fix)
        received = (
            received + int(delta[1])
            if delta
            else int(one(re.findall(r"signed for (\d+) in all", fix)))
        )
        balance = sent - received - destroyed - implanted
        require(balance >= 0, "negative balance")
        if c["round"] == 10:
            s = doc("site")
            require(facility in s and transfer in s, "receiver")
            size, lang, days, size2, lang2, days2 = one(
                re.findall(
                    r"(\d+)F sheath, language (\w+), and at least (\d+) remaining days.*?records (\d+)F, language (\w+), and (\d+) days",
                    s,
                )
            )
            eligible = (
                qualified
                and not affected
                and not notice
                and size == size2
                and lang == lang2
                and int(days) <= int(days2)
            )
            prior = one(re.findall("earlier booking was (RCN-\\w+)", d[c["queue_key"]]))
            prev_lot, prev_tr, *_ = route(d, earlier[prior])
            require(lot == prev_lot, "cross-lot")
            ack = history.get(prior, {})
            if (
                ack.get("route") == prev_tr
                and ack.get("lot") == lot
                and ack.get("action") in ("restore_supply", "keep_available")
            ):
                balance -= int(one(re.findall(r"keep back (\d+)", s)))
            if eligible:
                ship = max(0, min(balance, int(one(re.findall(r"short by (\d+)", s)))))
            act = "restore_supply" if ship else "block_dispatch"
        elif affected:
            rec, mon = balance, implanted
            act = (
                "close_verified",
                "patient_follow_up",
                "recover",
                "recover_and_monitor",
            )[2 * bool(rec) + bool(mon)]
        else:
            act = "retain_field_notice" if notice else "keep_available"
    return dict(
        route=transfer,
        lot=lot,
        action=act,
        recover_units=rec,
        monitor_units=mon,
        deliver_units=ship,
    )


def check():
    index = v1.load()
    a = archive(index)
    d = {
        r["case_key"]: a[r["document_id"]][1]
        for r in index["records"]
        if r["case_key"] and r["kind"] != "unlock"
    }
    cases = {c["case_id"]: c for c in index["long"]["cases"]}
    stats = Counter()
    history = {}
    for w in WINDOWS:
        t, f, q = build(index, a, history)
        validate(t, f, q)
        for p in t["points"]:
            if p["round"] != w:
                continue
            obj = p["object"]
            key = p["root"]
            docs = leaves(t, p)
            candidate = dict(
                **p["expected"],
                evidence_ids=sorted({x["doc_id"] for x in docs.values()}),
            )
            require(
                score(t, p, candidate)["C"]
                and not score(t, p, {})["C"]
                and not score(t, p, None)["C"],
                obj,
            )
            require(not score(t, p, {**candidate, "action": "unknown"})["C"], obj)
            require(not score(t, p, {**candidate, "evidence_ids": []})["C"], obj)
            if obj in cases:
                business = resolve(d, cases[obj], cases, history)
                require(action(p, business), (obj, business, p["expected"]))
                history[obj] = business
                stats["source_replay"] += 1
            if obj.startswith("EDR-"):
                require(p["expected"]["action"] == "confirm_with_records", "review")
            for leaf in docs:
                active = set(docs) - {leaf}
                stats[
                    "alternative" if evaluate(t["nodes"], key, active) else "required"
                ] += 1
            stats[w] += 1
    require(
        sum(stats[w] for w in WINDOWS) == 130 and stats["source_replay"] == 60, "volume"
    )
    return dict(
        counts=stats,
        oracle=100,
        blank=0,
        omission=0,
        files=len(a),
        bytes=sum(len(s.encode()) for _, s, _ in a.values()),
        corpus=digest(encode(a)),
        nodes=len(t["nodes"]),
        coverage=100,
    )


if __name__ == "__main__":
    print(encode(check()).decode(), end="")
