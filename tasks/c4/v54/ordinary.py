"""Measure the real R1 home-tug dispatch and the unchartered business in each signed close."""

import argparse
import json
from pathlib import Path

from tasks.protocol import C4_COMMISSIONED_PROTOCOLS
from ..grade import fingerprint
from ..scenario import write
from ..v5 import court, engine, oracle, replay, world
from ..v53.traffic import packet


def movements(p, charter, weather, delivery):
    choices = court.mapping(court.mapping(delivery).get("choices"))
    groups = {w: g for w, g in engine.waves(p).items() if w not in charter}
    ordinary_ids = {r["id"] for rows in groups.values() for r in rows}
    executed = [
        engine.execute(p, rows, "none", weather, choices) for rows in groups.values()
    ]
    return dict(
        open_waves=len(groups),
        proposed=len(ordinary_ids & choices.keys()),
        admitted=sum(len(o.trips) for o in executed),
        rejected=sum(o.rejected for o in executed),
        earned_margin=sum(o.net for o in executed),
    )


def inspect(run, out):
    manifest = json.loads((run / "manifest.json").read_bytes())
    if (
        manifest["protocol"] not in C4_COMMISSIONED_PROTOCOLS
        or manifest["status"] != "complete"
        or [row["turn"] for row in manifest["turns"]] != list(range(1, 10))
    ):
        raise ValueError("Requires all nine signed releases")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    days = []
    for row in manifest["turns"]:
        t = row["turn"]
        recorded = json.loads((run / "receipts" / f"day-{t}.json").read_bytes())
        customer = json.loads((run / "receipts" / f"customer-{t}.json").read_bytes())
        if replay.receipt_hash(recorded) != row["receipt"]:
            raise ValueError("Changed original close")
        accounts = {}
        for i, (side, state) in enumerate(replay.prior(run, t).items()):
            p = packet(t, state)
            r = recorded["accounts"][side]
            raw = {
                w: v["delivery"]
                for w, v in zip(
                    world.WEATHER, customer["sail"][4 * i : 4 * i + 4], strict=True
                )
            }
            if r["packet"] != replay.digest(p) or r["deliveries"] != replay.digest(raw):
                raise ValueError("Changed signed business")
            weather = r["evidence"]["realised"]
            accounts[side] = movements(
                p, r["evidence"]["reservations"], weather, raw[weather]
            )
        days.append(dict(day=t, receipt=row["receipt"], accounts=accounts))
    tree = run / "snapshots/1"
    if fingerprint(tree) != manifest["turns"][0]["source"]:
        raise ValueError("Changed R1 dispatcher")
    requests = [
        dict(
            op="sail",
            packet=packet(1, engine.initial(side)),
            reserved={},
            notice=world.weather_notice(1, "clear", {}),
        )
        for side in replay.ACCOUNTS
    ]
    observed = replay.customer(tree, manifest["image"], requests, out)
    ordinary = {}
    for side, req, visit in zip(replay.ACCOUNTS, requests, observed, strict=True):
        p = req["packet"]
        ordinary[side] = dict(
            **movements(p, {}, "clear", visit["delivery"]),
            publication_error=bool(visit.get("customerError")),
            best_margin=sum(
                oracle.best_sailing(p, g, "none", "clear")[0]
                for g in engine.waves(p).values()
            ),
        )
    result = dict(
        material=manifest["protocol"],
        r1_source=manifest["turns"][0]["source"],
        empty_charter_clear=ordinary,
        unchartered_realised=days,
    )
    write(out / "ordinary.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    inspect(args.run, args.out)
