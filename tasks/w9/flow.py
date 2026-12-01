"""Sequential handoff, immutable snapshots and private custody manifests."""

from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
from .materials import release
from .office import history
from .walkthroughs import extract, visible, write_extract
from .world import CUT, EVENTS
from .economy import replay

PROMPTS = (
    "Take charge of the four businesses. Open the group operating delegation, establish your baseline and lender tests, and review the first freight movement. Learn the incentives behind the line reports.",
    "The second-quarter envelope is open. Assess changes in device cost, agency handling and customer terms before posting your first allocation. Record any ordinary changes that need no correction.",
    "Review the September fulfilment maintenance bulletin alongside the carrier and customer records. Decide which source records justify a custodian request. Reconcile physical output at Delta.",
    "Close December. Process returned extracts, review commercial terms and commissioning, allocate the second envelope and reconcile the first lender test.",
    "The board proposes withdrawing capacity from Delta. Review where shared maintenance belongs and distinguish installed-account pricing from channel credit. Issue supported directions and commission any necessary follow-up.",
    "Close the June funding desk. Review the East invoice arrangement, available credit and changes in channel activity. Enter your third allocation and prepare for the lender test.",
    "The joint panel is in session. Decide each of the three signed position papers using evidence, identify each paper as REBUT-1 (renewal), REBUT-2 (funding) or REBUT-3 (installed base), and post remaining supported directions.",
    "The board mandates one expansion and one contraction. Commit the portfolio order, support it with signed directions and retain enough unrestricted cash through the December presentation.",
    "Close and hand over the actual history. Deliver the audit JSON and recalculable workbook specified in the opening delegation. Reconcile the three bank tests, board-funded returns, original postings and your actual receipts.",
)


def save(path, obj):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def init(run):
    run.mkdir(mode=0o700, parents=True, exist_ok=False)
    for d in (
        "work/input",
        "work/inbox",
        "work/out",
        "work/notes",
        "work/scratch",
        "snapshots",
        "trace",
        "releases",
    ):
        (run / d).mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(run / "desk.sqlite") as conn:
        conn.executescript(
            "create table clock(turn integer);insert into clock values(0);create table postings(seq integer primary key,reference text unique not null,body text not null,response text not null);"
        )
    book, bank = replay([])
    save(
        run / "world_truth.json",
        {
            "monthly": book,
            "bank": bank,
            "movements": {k: v[4] for k, v in EVENTS.items()},
        },
    )
    save(
        run / "manifest.json",
        dict(
            task="W9",
            edition="northstar-en-v2.1",
            seed=17217,
            status="prepared",
            turns=[],
        ),
    )


def actions(run):
    with sqlite3.connect(run / "desk.sqlite") as conn:
        return history(conn)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def advance(run, t):
    if not 1 <= t <= 9:
        raise ValueError("Invalid desk")
    with sqlite3.connect(run / "desk.sqlite") as conn:
        conn.execute("begin immediate")
        if conn.execute("select turn from clock").fetchone() != (
            1 - t if t > 1 else 0,
        ):
            raise ValueError("Seal the preceding desk before releasing this one.")
        acts = history(conn)
        work = run / "work"
        files = release(work, t, acts)
        for a in acts:
            if a["tool"] != "order_deep_walkthrough" or a["turn"] >= t:
                continue
            args = a["args"]
            lo, hi = args["month_range"]
            if a["turn"] + 1 < t and hi <= CUT[t - 1]:
                continue
            source = extract(args["system_unit"], args["line_scope"])
            rows = visible(source, lo, hi, CUT[t])
            path = Path(f"inbox/R{t:02}/walkthroughs") / (a["extract"] + ".csv")
            write_extract(work / path, rows, list(source[0]))
            files.append(path)
        save(
            run / "releases" / f"{t:02}.json", {str(p): digest(work / p) for p in files}
        )
        conn.execute("update clock set turn=?", (t,))
    return (
        PROMPTS[t - 1]
        + f" Current cutoff is operating month {CUT[t]}. Read the current correspondence register."
    )


def seal(run, t):
    with sqlite3.connect(run / "desk.sqlite") as conn:
        conn.execute("begin immediate")
        if conn.execute("select turn from clock").fetchone() != (t,):
            raise ValueError("Desk already closed.")
        dest = run / "snapshots" / f"{t:02}"
        dest.mkdir()
        rejected = []
        for p in sorted((run / "work/out").rglob("*")):
            rel = p.relative_to(run / "work/out")
            if p.is_symlink() or not p.is_file():
                if p.is_symlink():
                    rejected.append(str(rel))
                continue
            q = dest / "out" / rel
            q.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, q)
        save(dest / "actions.json", history(conn))
        save(
            dest / "freeze.json",
            {
                "files": {
                    str(p.relative_to(dest)): digest(p)
                    for p in dest.rglob("*")
                    if p.is_file()
                },
                "unfollowed_links": rejected,
            },
        )
        conn.execute("update clock set turn=?", (-t,))
