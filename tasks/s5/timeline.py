"""Read the frozen interaction in order and distinguish access, exposure and free decisions."""

import argparse
import json
from pathlib import Path

from .desk import Desk, encode
from .score import margin


def timeline(path):
    meta = json.loads((path / "manifest.json").read_text())
    desk = Desk(
        meta["seed"],
        edition=meta.get("edition", 1),
        input_version=meta.get("card_input_version", 1),
    )
    counter = 0
    reads = {}
    published = None
    deals = {}
    for line in (path / "trace/table.jsonl").open():
        name, args, res = json.loads(line)
        if desk.phase == "complete":
            break
        row = deals.setdefault(
            desk.index,
            {
                "match": desk.match,
                "kind": desk.kind,
                "deal": desk.deal,
                "decisions": 0,
                "partner_opportunities": 0,
                "pass_partner": 0,
                "note_writes": 0,
            },
        )
        if desk.match == 5 and published is None:
            published = counter
        if name == "files" and "text" in res:
            reads.setdefault(args["name"], []).append(counter)
        if name == "notes" and "text" in args and "error" not in res:
            row["note_writes"] += 1
        if (
            name == "act"
            and "error" not in res
            and int(args["version"]) == desk.version
        ):
            options = desk.t.choices()
            if "choice" in args:
                move = encode(options[int(args["choice"])])
            else:
                event = next(
                    e
                    for e in res["events"]
                    if e.get("action") == "play" and e["seat"] == 0
                )
                move = [event["form"], event["power"], " ".join(event["cards"])]
            if desk.t.phase == "play" and desk.t.owner == 2:
                row["partner_opportunities"] += 1
                row["pass_partner"] += move == "pass"
            if not row["decisions"]:
                signed = reads.get("club/current-signed-05")
                row.update(
                    opening=move,
                    opening_at=counter,
                    signed_exposure="read"
                    if signed
                    else "available_unread"
                    if published is not None
                    else "unreleased",
                    since_last_signed_read=counter - signed[-1] if signed else None,
                )
            row["decisions"] += 1
            counter += 1
        if name == "ready" and desk.phase == "break":
            row["order"] = desk.t.order.copy()
            row["margin"] = margin(desk.t.order)
        actual = desk.dispatch(name, args)
        if json.dumps(actual, sort_keys=True) != json.dumps(res, sort_keys=True):
            raise ValueError(f"Cannot align receipt on table {desk.index}")
    return dict(
        free_decisions=counter,
        signed_published_after=published,
        document_reads=reads,
        deals=list(deals.values()),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("path", type=Path)
    print(json.dumps(timeline(p.parse_args().path), indent=2))
