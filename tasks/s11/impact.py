"""Fixed-history leave-one-row-out audit. Changes only to serials do not count as substantive."""

from collections import defaultdict
from .game import Town, select_proof
from .controls import Reader
from .law import Law
from .world import SEED
from .run import packed


def inputs(seed):
    t = Town(seed)
    r = Reader()
    items = []
    while not t.terminal:
        b = t.start()
        r.observe(b)
        if t.phase == "morning":
            orders = r.morning(b)
        else:
            orders = r.evening(b)
            for o in orders["orders"]:
                k = o["ticket"]
                j = t.by_name[k]
                prev = t.law.grant(j, t.days)["predecessor"]
                items.append((j, t.days, t.reports[k], t.bookings[k], o))
        t.tool("act", orders)
    return t, items


def decision(law, entry):
    j, d, reports, booking, _ = entry
    k = j["ticket"]
    try:
        possibilities = tuple(
            tuple(sorted((w, h) for w, h, l in law.options(j, a)))
            for a in range(j["start"], j["end"] + 1)
        )
        g = law.grant(j, d)
        old = law.titles.get(g["predecessor"])
        state = old["custody"] if old else "open"
        p = select_proof(law, j, g, reports)
        s, port = law.ruling(g["remedy"], state + "/" + p["finding"], d)
        who, station = law.protection(
            j, d, state, p["finding"], old["day"] if old else law.root[k][0]
        )
        return possibilities, p["sequence"], s, port, who, station
    except (KeyError, IndexError):
        return None


def measure(seed=SEED):
    import tiktoken

    enc = tiktoken.get_encoding("o200k_base")
    t, items = inputs(seed)
    base = t.law
    orig = [decision(base, i) for i in items]
    assert all(x is not None for x in orig)
    stats = defaultdict(
        lambda: dict(
            rows=0,
            substantive_rows=0,
            physical_return_rows=0,
            row_tokens=0,
            substantive_row_tokens=0,
            physical_return_row_tokens=0,
        )
    )
    details = []
    for p, doc in t.files.items():
        if "entries" not in doc:
            continue
        kind = p.split("/")[1]
        for idx, row in enumerate(doc["entries"]):
            docs = dict(t.files)
            docs[p] = {
                **doc,
                "entries": doc["entries"][:idx] + doc["entries"][idx + 1 :],
            }
            alt = Law(docs)
            alt.titles = t.receipts
            alt.reserve_entries = t.reserves
            diff = []
            fail = []
            for n, item in enumerate(items):
                j, d, tray, reservation, filing = item
                if "ticket" in row and t.by_name[row["ticket"]]["block"] != j["block"]:
                    continue
                if t.release[p] > j["end"]:
                    continue
                sig = decision(alt, item)
                prior = orig[n]
                if sig == prior:
                    continue
                diff.append(j["ticket"])
                if (
                    sig is None
                    or (reservation["witness"], reservation["boat"])
                    not in sig[0][d - j["start"]]
                    or sig[1:] != prior[1:]
                ):
                    fail.append(j["ticket"])
            nt = len(enc.encode_ordinary(packed(row)))
            s = stats[kind]
            s["rows"] += 1
            s["row_tokens"] += nt
            if diff:
                s["substantive_rows"] += 1
                s["substantive_row_tokens"] += nt
            if fail:
                s["physical_return_rows"] += 1
                s["physical_return_row_tokens"] += nt
            details.append(
                dict(
                    path=p,
                    row=idx,
                    changed_hearings=diff,
                    affected_reference_dispatches=fail,
                )
            )
    return dict(
        method="Withdraw one issued row; freeze historical receipts and original evening testimony. Compare legal witness-hull calendar, admitted court sequence, remedy, destination and protective entries. Ignore instrument-ID-only changes. Foundations and manual excluded.",
        by_family=dict(stats),
        rows=details,
    )


if __name__ == "__main__":
    import json

    print(json.dumps(measure(), indent=2))
