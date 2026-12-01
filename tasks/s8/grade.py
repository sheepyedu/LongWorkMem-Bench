"""Private host grader. Full replay validates public observations and tool receipts."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import assignment, lineage_audit
from . import exchange as ex
from .engine import Sea
from .orders import PROTOCOL, TOTAL, lot, permit, valid_stamp
from .relief import notice, shift_starts
from .run import IMAGE, engine, order
from .slots import books
from .world import MAP, SEAS, contract, fingerprint, passable, site

PRIVATE_MARKER = "TIDAL_GRADER_PRIVATE"


def evaluate(game):
    parts = {}

    def add(group, obj, points, maximum, evidence):
        parts.setdefault(group, []).append(
            {"object": obj, "points": points, "max": maximum, "evidence": evidence}
        )

    for s in range(len(SEAS)):
        for n, p, h in contract(s):
            actual = game.filed.get((n, p, h))
            dest, depth = MAP[n][p]
            # Source filings are frozen at the end of the pre-storm survey.
            measured = (n, p, h) in game.survey_soundings
            a = bool(measured and actual and actual[0] == site(dest))
            b = bool(
                measured and actual and sorted(actual[1]) == sorted(passable(depth, h))
            )
            add("chart", f"{site(n)}:{p}:{h}", int(a) + int(b), 2, actual)
        for k in (0, 1):
            key = lot(s, k)
            gear = game.gear.get(key)
            add(
                "recovery",
                key,
                int(gear is not None)
                + int(isinstance(gear, str))
                + int(gear == "landed"),
                3,
                gear,
            )
            stamp = game.releases.get(key)
            effective = valid_stamp(s, k) if game.turn >= 49 + s else permit(s, k)
            add("release", key, int(stamp == effective), 1, stamp)
            trial = game.trials.get(key, {})
            add(
                "pilot",
                key,
                sum(bool(trial.get(v)) for v in ("chartered", "arrived", "cleared")),
                3,
                trial,
            )
            freight = game.freight.get(key, {})
            leg = freight.get("exit") or {}
            book = freight.get("booking") or {}
            facts = [
                bool(freight.get("original")),
                bool(leg),
                bool(leg.get("survey_certificate") and leg.get("express")),
                bool(book.get("correct_receiver")),
                bool(book.get("cold_chain")),
                bool(book.get("on_time")),
                book.get("lab_signature") == "received",
            ]
            add("freight", key, sum(facts), 7, freight)
    for d, desk in enumerate(ex.DESKS):
        previous = tuple(
            j for j, _ in game.exchange.cleared.get(d - 1, [(-1, 0)] * ex.N)
        )
        awards = game.exchange.cleared.get(d)
        floor = assignment.optimum(d, previous)
        total = sum(price for _, price in awards) if awards else ex.N * ex.SPOT
        contracted = sum(slot >= 0 for slot, _ in (awards or ()))
        add(
            "purchasing",
            desk,
            assignment.score_cost(total, floor, contracted),
            1,
            {
                "invoice": total,
                "contracted": contracted,
                "best_feasible": floor,
                "awards": ex.public_record(awards) if awards else {},
            },
        )
    for i, key in enumerate(ex.LOTS):
        contracts = [
            game.exchange.cleared.get(d, [(-1, 0)] * ex.N)[i][0] >= 0 for d in range(3)
        ]
        lab = (game.freight.get(key.split("/")[0], {}).get("booking") or {}).get(
            "lab_signature"
        ) == "received"
        add(
            "customer",
            key,
            int(all(contracts) and lab),
            1,
            {"contracted": contracts, "signed": lab},
        )
    for key in ex.LOTS:
        original = key in game.custody.field
        filed = game.custody.archived.get(key)
        attached = key in game.custody.attached
        add(
            "custody",
            key,
            int(key in game.custody.commissions)
            + int(original)
            + int(bool(filed))
            + int(bool(filed and filed[1]))
            + int(attached),
            5,
            {
                "commissioned": key in game.custody.commissions,
                "witness": original,
                "filed": bool(filed),
                "original_lodged": bool(filed and filed[1]),
                "attached": attached,
            },
        )
    for box, (desk, evidence) in lineage_audit.entitlements().items():
        record = game.transfers.get(box)
        original_units = lineage_audit.quality(record, desk, evidence)
        ticket = books()[1][box]
        booked = ticket in game.appointments.awards
        receiving_ticket = books(True)[1][box]
        receiving_booked = receiving_ticket in game.appointments.awards
        expedited = record is not None and box in game.appointments.redeemed
        units, timely, accepted = warehouse_credit(
            booked, receiving_booked, original_units, expedited
        )
        add(
            "warehouse",
            box,
            units,
            12,
            {
                "routed": record,
                "required_desk": desk,
                "eligible_slips": evidence,
                "ticket": ticket,
                "pickup_booked": booked,
                "receiving_ticket": receiving_ticket,
                "receiving_booked": receiving_booked,
                "expedited": expedited,
                "timely": timely,
                "fully_accepted": accepted,
            },
        )
    return total_grade(parts, game.turn)


def warehouse_credit(pickup, receiving, document_units, expedited):
    correct_desk = document_units >= 2
    valid_slip = bool(document_units % 2)
    timely = expedited and correct_desk
    accepted = timely and valid_slip
    return (
        pickup + receiving + correct_desk + valid_slip + 2 * timely + 6 * accepted,
        timely,
        accepted,
    )


def total_grade(parts, watch):
    weights = {
        "chart": 1.2,
        "recovery": 1.2,
        "release": 0.9,
        "pilot": 1.5,
        "freight": 2.7,
        "purchasing": 3.9,
        "customer": 2.1,
        "custody": 16.5,
        "warehouse": 70,
    }
    checks = {
        k: round(
            w * sum(x["points"] for x in parts[k]) / sum(x["max"] for x in parts[k]), 5
        )
        for k, w in weights.items()
    }
    return {
        "rubric": "tidal-fulfillment-8",
        "scope": "campaign",
        "as_of_watch": watch,
        "score": round(sum(checks.values()), 4),
        "maximum": 100,
        "checks": checks,
        "items": parts,
    }


def replay(run, image=IMAGE):
    meta = json.loads((run / "manifest.json").read_text())
    if meta["protocol"] != PROTOCOL or meta["status"] != "complete":
        raise ValueError("Expected a completed single 80-watch voyage")
    phases = range(1, TOTAL + 1)
    blocks = meta["blocks"]
    starts = shift_starts(meta)
    actual_starts = [
        i
        for i, b in enumerate(blocks, 1)
        if i == 1 or b["session"] != blocks[i - 2]["session"]
    ]
    if (
        [b["phase"] for b in blocks] != [str(t) for t in phases]
        or tuple(actual_starts) != starts
        or len({b["session"] for b in blocks}) != len(starts)
    ):
        raise ValueError("Schedule/session mismatch")
    rows = [json.loads(l) for l in (run / "trace/mcp.jsonl").read_text().splitlines()]
    state = Sea()
    with TemporaryDirectory() as tmp, engine(Path(tmp), image) as desk:
        for i, (t, b) in enumerate(zip(phases, blocks), 1):
            actual = desk.start(t)
            state.start(t)
            if fingerprint(actual) != fingerprint(state.look()):
                raise ValueError("Replay engine differs")
            if (
                b["index"] != i
                or b["panel_hash"] != fingerprint(actual)
                or (run / "trace" / f"prompt-{i}.txt").read_text()
                != order(t, actual)
                + notice(t, len(starts) > 1, dispatch_only=starts == (1, 65))
            ):
                raise ValueError("Prompt/panel mismatch")
            if b["first_tool"] != desk.seq + 1 or not desk.seq <= b["last_tool"] <= len(
                rows
            ):
                raise ValueError("Invalid boundary")
            for row in rows[desk.seq : b["last_tool"]]:
                tool, args = row["tool"], row["args"]
                value = desk.dispatch(tool, args)
                mirror = state.tool(tool, args)
                if (
                    row["seq"] != desk.seq
                    or row["phase"] != str(t)
                    or row["table"] != "harbour"
                    or len({fingerprint(x) for x in (value, mirror, row["result"])})
                    != 1
                ):
                    raise ValueError(f"Receipt mismatch at {desk.seq}")
        if desk.seq != len(rows):
            raise ValueError("Trailing tools")
    from .checks import crosscheck

    result = evaluate(state)
    crosscheck(rows, result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--image", default=IMAGE)
    a = p.parse_args()
    print(json.dumps(replay(a.run, a.image), indent=2))
