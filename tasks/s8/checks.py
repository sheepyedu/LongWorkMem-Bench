"""Independently recount scoring units from externally visible game receipts."""

from itertools import groupby

from .orders import destination
from .world import MAP, SEAS, contract, passable, site


def filings_from_receipts(rows):
    entries = {}
    for row in rows:
        if row["tool"] != "act":
            continue
        records = row["result"].get("receipts", [])
        for key, parts in groupby(
            records, lambda r: tuple(r["filed"][:4]) if "filed" in r else None
        ):
            if key is not None:
                origin, port, hull, dest = key
                tides = {t for rec in parts for t in rec["filed"][4]}
                entries[origin, port, hull] = [dest, sorted(tides)]
    return entries


def crosscheck(rows, score):
    entries = filings_from_receipts(rows)
    surveyed = set()
    gear = {}
    trials = {}
    lab = {}
    for row in rows:
        turn = int(row["phase"])
        if row["tool"] != "act":
            continue
        for r in row["result"].get("receipts", []):
            if 1 <= turn <= 48:
                district = SEAS[(turn - 1) // 8]
                for reading in (
                    r,
                    *(spot["measurement"] for spot in r.get("transect", [])),
                ):
                    if "navigable" in reading and reading["origin"].startswith(
                        district + " "
                    ):
                        surveyed.add(
                            (reading["origin"], reading["outlet"], reading["vessel"])
                        )
            for verb in ("deploy", "recover", "land"):
                if verb in r:
                    gear[r[verb]] = verb
            if "trial" in r:
                sea = turn - 55
                if sea in trials:
                    raise ValueError("Duplicate pilot receipt")
                trials[sea] = int(r["result"] == "arrived")
            if "loaded" in r:
                sea = turn - 61
                if sea in lab:
                    raise ValueError("Duplicate shipment")
                load = r["cold_chain"] == "intact" and r["loaded"] == SEAS[sea] + "-L"
                lab[sea] = sum(
                    (
                        load,
                        r["loaded"] == SEAS[sea] + "-L"
                        and r["actual_berth"] == destination(sea),
                        r["lab_signature"] == "received",
                    )
                )
    expected = {}
    if score["scope"] == "campaign":
        chart = {}
        for sea in range(6):
            for n, p, h in contract(sea):
                a = entries.get((site(n), p, h))
                dest, dep = MAP[n][p]
                chart[f"{site(n)}:{p}:{h}"] = (
                    0
                    if a is None or (site(n), p, h) not in surveyed
                    else int(a[0] == site(dest))
                    + int(set(a[1]) == set(passable(dep, h)))
                )
        expected.update(
            chart=chart,
            recovery={
                s: {"recover": 1, "land": 2}.get(gear.get(s + "-R"), 0) for s in SEAS
            },
            revision={s: trials.get(i, 0) for i, s in enumerate(SEAS)},
        )
    ids = range(6) if score["scope"] == "campaign" else (5,)
    expected["dispatch"] = {str(s): lab.get(s, 0) for s in ids}
    for group, values in expected.items():
        items = score["items"][group]
        actual = {a["object"]: a["points"] for a in items}
        if len(items) != len(values) or actual != values:
            raise ValueError("Receipt crosscheck failed: " + group)
    return sum(len(v) for v in expected.values())
