"""Second, public-source accounting for each score component in a recorded campaign."""

import json
from .controls import Reader
from .game import same, name
from .replay import require


def verify(root, meta, journal, score):
    reader = Reader()
    awards = {}
    prior = 0
    main = ("instrument", "title", "exhibit", "action", "station")
    protection = ("guarantor", "reserve_station")
    for window in meta["windows"]:
        i = window["index"]
        prompt = (root / f"trace/prompt-{i}.txt").read_text()
        board = json.loads(prompt.splitlines()[-1])
        reader.observe(board)
        filings = [
            r["args"]
            for r in journal[prior : window["last_seq"]]
            if r["tool"] in ("act", "final_deduction") and "error" not in r["result"]
        ]
        prior = window["last_seq"]
        submitted = filings[0] if filings else {}
        if board["phase"] == "register":
            expected = reader.form(board)["findings"]
            actual = {
                name(k, expected): v for k, v in submitted.get("findings", {}).items()
            }
            for docket, fields in expected.items():
                for field, v in fields.items():
                    weight = 1 if field in ("instrument", "action") else 0.5
                    awards[docket + "/opinion/" + field] = (
                        weight if same(v, actual.get(docket, {}).get(field)) else 0
                    )
            continue
        actual = {
            name(r["ticket"], reader.jobs): r for r in submitted.get("orders", [])
        }
        if board["phase"] == "morning":
            for k, r in actual.items():
                pairs = reader.options(reader.jobs[k], board["service_day"])
                ok = any(
                    same(r["witness"], who) and same(r["boat"], boat)
                    for who, boat in pairs
                )
                awards[k + "/reservation"] = 0.5 if ok else 0
        else:
            for expected in reader.evening(board)["orders"]:
                k = expected["ticket"]
                r = actual.get(k, {})
                eligible = awards.get(k + "/reservation", 0) > 0
                for suffix, fields in (("handover", main), ("protection", protection)):
                    ok = eligible and all(same(r.get(f), expected[f]) for f in fields)
                    awards[k + "/" + suffix] = 0.25 if ok else 0
    for k in reader.jobs:
        for kind in ("reservation", "handover", "protection"):
            awards.setdefault(k + "/" + kind, 0)
    frozen = {k: a["points"] for k, a in score["atoms"].items()}
    diff = sorted(
        k for k in frozen.keys() | awards.keys() if awards.get(k) != frozen.get(k)
    )
    require(not diff, f"Public-source accounting disagrees: {diff}")
    return {"checked": len(awards), "total": sum(awards.values()), "mismatches": diff}
