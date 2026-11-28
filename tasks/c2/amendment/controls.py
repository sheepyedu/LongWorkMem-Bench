"""Offline positive and deployed-code trajectories. No provider calls."""

import json
import os
from pathlib import Path
import shutil
import sys
from tasks.c1.runstate import freeze
from tasks.c2.scenario import write
from tasks.c2.subscriber import receipts, publish
from . import runner
from .scenario import (
    CHANNELS,
    PROMPTS,
    NAMES,
    VERSION,
    SCORING_REVISION,
    MATERIAL_REVISION,
)
from .grade import grade, runcli


def repair(work):
    p = work / "project/clearing_store.py"
    s = (
        p.read_text()
        .replace(
            "if exists:return",
            """if exists:
        if exists[0]!=raw:raise ValueError("conflicting sheet")
        return""",
        )
        .replace(
            'if sheet["kind"]=="register":relay.sync(db,sheet["entries"])',
            'if sheet["kind"]=="register":relay.sync(db,list(versions(db,"register",10**9))[-1]["entries"])',
        )
        .replace("order by seq", "order by known,tag")
        .replace(
            "return relay.resolve(db,address,sent)",
            """rs=list(versions(db,"register",known))
    matches=[(relay.instant(r["effective"]),r["booking"]) for r in (rs[-1]["entries"] if rs else []) if r["address"]==address and relay.instant(r["effective"])<=relay.instant(sent)]
    return max(matches)[1] if matches else None""",
        )
        .replace("ChainMap(*group)", "ChainMap(*reversed(list(group)))")
    )
    p.write_text(s)
    p = work / "project/clearing_batch.py"
    s = (
        p.read_text()
        .replace(
            "if address not in self.data:",
            'cache=(address,case["sent_at"])\n        if cache not in self.data:',
        )
        .replace(
            'self[address]=self.get_at(address,case["accepted_at"])',
            'self[cache]=self.get_at(address,case["sent_at"])',
        )
        .replace("return self[address]", "return self[cache]")
        .replace(
            'credit=who==order["booking"]',
            'sig=case["carrier"]\n        credit=who==order["booking"] and sig["uid"]==order["uid"] and relay.instant(sig["utc"])==relay.instant(order["due"]) and sig["status"]=="CONFIRMED"',
        )
        .replace(
            'already=delivered.get("utc")==order["due"]',
            'already=delivered.get("status")=="CONFIRMED" and relay.instant(delivered.get("utc"))==relay.instant(order["due"])',
        )
        .replace('o["channel"]+".ics"', 'o["case"]+".ics"')
    )
    p.write_text(s)
    p = work / "project/clearing.py"
    s = p.read_text()
    i = s.index("        known=max")
    j = s.index('    elif op=="emit"', i)
    s = (
        s[:i]
        + """        snapshots={v:{r["case"]:r for r,_ in records(db,cases,direct,v)} for v in {q["asof"] for q in qs}}
        rows=[snapshots[q["asof"]][q["case"]] for q in qs]
"""
        + s[j:]
    )
    p.write_text(s)


def drive(run, mode="reference"):
    run.mkdir(exist_ok=False, parents=True)
    w = run / "work"
    runner.setup(w)
    image = "longworkmem-calendar:1"
    if mode in ("reference", "latest-view", "old-plan"):
        repair(w)
    if mode == "latest-view":
        p = w / "project/clearing_store.py"
        s = p.read_text().replace(
            'rs=list(versions(db,"register",known))',
            'rs=list(versions(db,"register",10**9))',
        )
        p.write_text(s)
    if mode == "old-plan":
        p = w / "project/clearing_batch.py"
        s = p.read_text().replace(
            "idx=orders(db,known)", "known=min(known,3)\n    idx=orders(db,known)"
        )
        p.write_text(s)
    meta = dict(
        protocol=VERSION,
        scoring_revision=SCORING_REVISION,
        material_revision=MATERIAL_REVISION,
        status="running",
        turns=[],
        image=image,
    )
    write(run / "manifest.json", meta)
    for t in range(1, len(PROMPTS) + 1):
        runner.release(run, t)

        def cli(*args):
            r = runcli(w, image, *args)
            if mode == "reference" and r["status"]:
                raise RuntimeError(r)
            return r

        # Use the business CLI, submitted files and real recipient, as in the formal run.
        for key in {1: ["REG-10"], 2: ["ORD-11", "CH-24"], 4: ["REG-37", "CH-38"]}.get(
            t, []
        ):
            cli("ingest", f"input/sheet-{key}.json")
        ls = {a: receipts(run, a, CHANNELS) for a in CHANNELS}
        write(w / "scratch/online.json", ls)
        if t == 3:
            cli(
                "plan",
                "input/carrier.json",
                "scratch/online.json",
                3,
                "out/frozen.json",
            )
        if t == 4:
            res = cli(
                "emit", "input/carrier.json", "scratch/online.json", 4, "out/wave"
            )
            if res["status"] == 0:
                for row in json.loads((w / "out/wave/dispatch.json").read_bytes()):
                    publish(run, t, **row, channels=CHANNELS)
            shutil.copy2(w / "data/portal.sqlite", w / "out/backup.sqlite")
        if t == 5:
            cli(
                "history",
                "input/carrier.json",
                "scratch/online.json",
                "input/review.json",
                "out/review.json",
            )
        freeze(w, run / f"snapshots/{t}")
        write(
            run / f"receipts/{t}.json",
            {a: receipts(run, a, CHANNELS) for a in CHANNELS},
        )
        meta["turns"].append({"turn": t})
    meta["status"] = "complete"
    write(run / "manifest.json", meta)
    s = grade(run)
    write(run / "grade.json", s)
    print(mode, s["total"], len(s["items"]), flush=True)


if __name__ == "__main__":
    drive(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "reference")
