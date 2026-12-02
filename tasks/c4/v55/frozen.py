"""Measure the signed archive service on already frozen programs from earlier contracts."""

import argparse
import json
from pathlib import Path

from ..grade import fingerprint
from ..scenario import write
from ..v5 import replay, world
from ..v55 import scenario, settlement

SUPPORTED = {"crossport-5.3", "crossport-5.4", "crossport-5.4.1"}


def read(path):
    return json.loads(path.read_bytes())


def review(run, out):
    manifest = read(run / "manifest.json")
    old = read(run / "evaluation/score.json")
    if (
        manifest.get("protocol") not in SUPPORTED
        or manifest.get("scoring") != "5.2"
        or manifest["status"] != "complete"
        or [r["turn"] for r in manifest["turns"]] != list(range(1, 10))
    ):
        raise ValueError("Requires a complete original commissioning campaign")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    records = []
    rounds = []
    previous = []
    for row in manifest["turns"]:
        t = row["turn"]
        record = read(run / "receipts" / f"day-{t}.json")
        if (
            replay.receipt_hash(record) != row["receipt"]
            or fingerprint(run / "snapshots" / str(t)) != row["source"]
        ):
            raise ValueError(f"Changed original receipt or source at R{t}")
        previous.append(
            [account["points"]["history"] for account in record["accounts"].values()]
        )
        case = None
        if t in settlement.COMPARISONS:
            case = settlement.compare_ports(
                run, t, manifest["image"], out, row["source"]
            )
            original = next(c for c in old["paired"]["cases"] if c["day"] == t)
            if case != original:
                raise ValueError(
                    f"Original and fresh fixed port decisions differ at R{t}"
                )
            record["history_decision"] = case
        totals = {}
        if t >= 5:
            states = replay.prior(run, t)
            data = read(run / "receipts" / f"customer-{t}.json")["sail"]
            for index, side in enumerate(replay.ACCOUNTS):
                port = record["accounts"][side]
                p = scenario.packet(t, states[side])
                visits = data[4 * index : 4 * index + 4]
                reports = {
                    w: v["delivery"] for w, v in zip(world.WEATHER, visits, strict=True)
                }
                if (
                    replay.digest(p) != port["packet"]
                    or replay.digest(reports) != port["deliveries"]
                ):
                    raise ValueError(
                        f"Changed frozen customer publication at R{t}/{side}"
                    )
                choice = case["accounts"][side] if case is not None else None
                settlement.accept_archives(p, port, visits, choice)
                totals[side] = {
                    w: v["voyage_archive"]["fraction"]
                    for w, v in port["archive_client"]["forecasts"].items()
                }
        rounds.append(
            dict(
                day=t,
                source=row["source"],
                original_receipt=row["receipt"],
                archives=totals,
            )
        )
        records.append(record)
    observed = replay.score(records)
    if abs(sum(map(sum, previous)) / 18 - old["groups"]["history"]) > 1e-10:
        raise ValueError("Original historic service disagrees with its scorecard")
    for group, points in old["groups"].items():
        if group != "history" and abs(points - observed["groups"][group]) > 1e-10:
            raise ValueError(f"Independent physical group changed: {group}")
    result = dict(
        condition="offline review of earlier deliveries",
        source_material=manifest["protocol"],
        original_scoring=manifest["scoring"],
        original_points=old["points"],
        original_groups=old["groups"],
        review_scoring=scenario.SCORING,
        review_points=observed["points"],
        review_groups=observed["groups"],
        paired=settlement.paired_report(records),
        rounds=rounds,
    )
    write(out / "score.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    result = review(args.run.resolve(), args.out.resolve())
    print(result["original_points"], result["review_points"])
