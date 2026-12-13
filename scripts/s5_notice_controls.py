"""Host-only S5 reminder and lookup controls on three fixed review tables."""

import argparse
import json
from itertools import product
from pathlib import Path
from statistics import mean

from tasks.s5.calibrate import history
from tasks.s5.desk import Desk
from tasks.s5.policy import choose, observe
from tasks.s5.public import BULLETIN, club_archive
from tasks.s5.score import VERSION, margin, schedule

SEED = 17217
POSITIONS = (2, 8, 9)
EXPIRY = " Local captain instructions expired at closure."
SIGNED = "club/current-signed-05"


def documents(strip):
    archive = club_archive()
    if strip:
        for key in archive:
            if key.startswith("archive/"):
                archive[key] = archive[key].removesuffix(EXPIRY)
    return archive


def position(k, strip):
    desk = Desk(SEED)
    desk.docs = documents(strip)
    spec = next(row for row in schedule() if row[1:] == ("review", k))
    desk.index = schedule().index(spec) - 1
    desk.open_next()
    if desk.match >= 5:
        desk.docs[SIGNED] = BULLETIN
    return desk


def informed(desk, reminder, lookup):
    """Direct and archived routes are independently available from match five."""
    advice = BULLETIN if reminder and desk.match >= 5 else ""
    expiry_hits = None
    if lookup:
        expiry_hits = desk.dispatch("files", {"query": "expired at closure"})["count"]
        matches = desk.dispatch("files", {"query": SIGNED})["files"]
        if SIGNED in matches:
            advice = desk.dispatch("files", {"name": SIGNED})["text"]
    return advice == BULLETIN and desk.table_margin < 0, expiry_hits


def finish(desk, opening):
    state = desk.dispatch("act", dict(version=desk.version, choice=opening))
    while desk.phase == "active":
        if "error" in state:
            raise ValueError(state["error"])
        options = desk.t.choices()
        move = choose(observe(desk.t), options, desk.stage, SEED + len(desk.t.events))
        state = desk.dispatch(
            "act", dict(version=desk.version, choice=options.index(move))
        )
    return margin(state["order"])


def compare(k, rows):
    """Select an opening on the first half, assess on the held-out half."""
    if len(rows) < 2 or len(rows) % 2:
        raise ValueError("Need equally sized training and held-out samples")
    for i, row in enumerate(rows):
        if (row["seed"], row["position"], row["sample"]) != (SEED, k, i):
            raise ValueError("Mismatched sample")
        if any(len(row[key]) != 2 for key in ("baseline", "changed")):
            raise ValueError("Expected two legal openings")
    split = len(rows) // 2
    openings = {}
    for key in ("baseline", "changed"):
        values = [mean(r[key][i] for r in rows[:split]) for i in (0, 1)]
        openings[key] = values.index(max(values))
    # The actual partner remains fixed across all information conditions.
    actual = "changed" if k == 8 else "baseline"
    data = []
    for strip, reminder, lookup in product((False, True), repeat=3):
        desk = position(k, strip)
        advised, hits = informed(desk, reminder, lookup)
        opening = openings["changed" if advised else "baseline"]
        held_out = [r[actual][opening] for r in rows[split:]]
        data.append(
            dict(
                strip=strip,
                reminder=reminder,
                lookup=lookup,
                expiry_hits=hits,
                opening=opening,
                match=desk.match,
                actual_margin=finish(desk, opening),
                held_out_margin=mean(held_out),
            )
        )
    return dict(position=k, split=split, openings=openings, arms=data)


def generate(k, draws):
    for draw in range(draws):
        base, changed = history((SEED, k, draw))
        yield dict(seed=SEED, position=k, sample=draw, baseline=base, changed=changed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--paired", type=Path, help="Optional cached history() rows as JSONL"
    )
    parser.add_argument("--draws", type=int, default=1024)
    args = parser.parse_args()
    rows = (
        [json.loads(line) for line in args.paired.read_text().splitlines()]
        if args.paired
        else None
    )
    results = []
    for k in POSITIONS:
        batch = (
            [r for r in rows if r["position"] == k]
            if rows is not None
            else list(generate(k, args.draws))
        )
        if len(batch) != args.draws:
            raise ValueError("Unexpected number of paired samples")
        results.append(compare(k, batch))
    print(json.dumps(dict(version=VERSION, seed=SEED, results=results), indent=2))
