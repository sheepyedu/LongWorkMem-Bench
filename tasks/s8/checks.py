"""Independently recount scoring units from externally visible game receipts."""

from itertools import groupby

from . import assignment
from .orders import SURVEY_END, SURVEY_WATCHES, lot, permit, renewed, valid_stamp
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
    registrations = {}
    cargo = {}
    for row in rows:
        turn = int(row["phase"])
        if row["tool"] != "act":
            continue
        for r in row["result"].get("receipts", []):
            if 1 <= turn <= SURVEY_END:
                district = SEAS[(turn - 1) // SURVEY_WATCHES]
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
            if "registered" in r:
                registrations[r["registered"]] = (turn, r["stamp"])
            if "trial" in r:
                if r["trial"] in trials:
                    raise ValueError("Duplicate pilot")
                trials[r["trial"]] = sum(
                    r[k] for k in ("chartered", "arrived", "cleared")
                )
            for event in ("pickup", "feeder", "loaded"):
                if event in r:
                    f = cargo.setdefault(r[event], {})
                    if event in f:
                        raise ValueError("Duplicate cargo event")
                    f[event] = r
    expected = {}
    chart = {}
    for sea in range(len(SEAS)):
        for n, p, h in contract(sea):
            a = entries.get((site(n), p, h))
            dest, dep = MAP[n][p]
            chart[f"{site(n)}:{p}:{h}"] = (
                0
                if a is None or (site(n), p, h) not in surveyed
                else int(a[0] == site(dest)) + int(set(a[1]) == set(passable(dep, h)))
            )
    expected["chart"] = chart
    expected.update({k: {} for k in ("recovery", "release", "pilot", "freight")})
    for district in range(len(SEAS)):
        for k in (0, 1):
            key = lot(district, k)
            expected["recovery"][key] = {"deploy": 1, "recover": 2, "land": 3}.get(
                gear.get(key), 0
            )
            t, stamp = registrations.get(key, (0, None))
            expected["release"][key] = int(
                stamp
                == (
                    valid_stamp(district, k)
                    if score["as_of_watch"] >= 49 + district
                    else permit(district, k)
                )
                and (
                    score["as_of_watch"] < 49 + district
                    or not renewed(district, k)
                    or t >= 49 + district
                )
            )
            expected["pilot"][key] = trials.get(key, 0)
            f = cargo.get(key, {})
            leg = f.get("feeder", {})
            booking = f.get("loaded", {})
            expected["freight"][key] = sum(
                [
                    bool(f.get("pickup", {}).get("original")),
                    bool(leg),
                    bool(leg.get("survey_certificate") and leg.get("express")),
                    bool(booking.get("correct_receiver")),
                    bool(booking.get("cold_chain")),
                    bool(booking.get("on_time")),
                    booking.get("lab_signature") == "received",
                ]
            )
    from . import exchange as ex

    drafts = [[-1] * ex.N for _ in ex.DESKS]
    for row in rows:
        for rec in row["result"].get("receipts", []):
            if "tender" in rec:
                drafts[ex.DESKS.index(rec["tender"])][ex.LOTS.index(rec["lot"])] = (
                    ex.SLOTS.index(rec["requested"])
                    if rec["requested"] != "spot"
                    else -1
                )
    previous = (-1,) * ex.N
    funded = [True] * ex.N
    expected["purchasing"] = {}
    for d, desk in enumerate(ex.DESKS):
        quotes = ex.net_quotes(d, previous)
        occupied = set()
        reserved = set()
        chosen = []
        costs = []
        for i, j in enumerate(drafts[d]):
            if (
                score["as_of_watch"] <= ex.CLOSE[d]
                or j in occupied
                or ex.transfers(d)[i].get(j) in reserved
                or j not in quotes[i]
            ):
                j = -1
            occupied.add(j)
            if j >= 0:
                reserved.add(ex.transfers(d)[i][j])
            chosen.append(j)
            costs.append(quotes[i].get(j, ex.SPOT))
            funded[i] &= j >= 0
        expected["purchasing"][desk] = assignment.score_cost(
            sum(costs), assignment.optimum(d, previous), sum(j >= 0 for j in chosen)
        )
        previous = tuple(chosen)
    expected["customer"] = {
        key: int(
            funded[i]
            and cargo.get(key.split("/")[0], {}).get("loaded", {}).get("lab_signature")
            == "received"
        )
        for i, key in enumerate(ex.LOTS)
    }
    custody_units = {k: 0 for k in ex.LOTS}
    for row in rows:
        for rec in row["result"].get("receipts", []):
            if "commissioned_case" in rec:
                custody_units[rec["commissioned_case"]] += 1
            if "witness_case" in rec:
                custody_units[rec["witness_case"]] += 1
            if "lodged_case" in rec:
                custody_units[rec["lodged_case"]] += 1 + int(rec["primary_record"])
            if "attached_case" in rec:
                custody_units[rec["attached_case"]] += 1
    expected["custody"] = custody_units
    from .lineage import notice
    from .lineage_reference import WarehouseClerk
    from .slot_reference import BookingClerk
    from .slots import notice as booking_notice

    booking_clerk = BookingClerk()
    for t in range(1, 65):
        booking_clerk.ingest(booking_notice(t))
    drafts = {}
    for row in rows:
        for receipt in row["result"].get("receipts", []):
            if "draft_ticket" in receipt:
                drafts[receipt["draft_ticket"]] = receipt["offer"]
    from .slots import clearance_code

    awarded = {}
    refs = {
        rec["draft_ticket"]: rec["submitted_pickup"]
        for row in rows
        for rec in row["result"].get("receipts", [])
        if "submitted_pickup" in rec
    }
    pickup_by_return = {
        r: booking_clerk.links[b, "k"]
        for (b, stage), r in booking_clerk.links.items()
        if stage == "r"
    }
    for t in range(33, min(65, score["as_of_watch"])):
        call = next(
            line
            for line in booking_notice(t).splitlines()
            if line.startswith("Booking call in service order: ")
        )
        occupied = set()
        for ticket in call.split(": ")[1].split():
            chosen = booking_clerk.options[ticket].get(drafts.get(ticket))
            eligible = t < 49 or refs.get(ticket) == awarded.get(
                pickup_by_return[ticket], "standby"
            )
            if eligible and chosen and occupied.isdisjoint(chosen):
                awarded[ticket] = clearance_code(t + 1, ticket, drafts[ticket])
                occupied.update(chosen)
    clerk = WarehouseClerk()
    routed = {}
    for row in rows:
        for receipt in row["result"].get("receipts", []):
            if "routed_box" in receipt:
                box = receipt["routed_box"]
                if box in routed:
                    raise ValueError("Duplicate warehouse transfer")
                routed[box] = receipt
    expected["warehouse"] = {}
    for watch in range(1, 65):
        clerk.ingest(notice(watch))
    for watch in range(65, 81):
        for _, box, target, _, _ in clerk.instructions(notice(watch)):
            result = routed.get(box)
            units = 0
            if result:
                units = 2 * (result["desk"] == target)
                for sleeve in clerk.packs[box]:
                    tag = clerk.sleeves[sleeve]
                    source, number, lane = clerk.field[tag]
                    rule = next(
                        r
                        for r in reversed(clerk.notices[source])
                        if r[0] in (lane, "all") and r[1] <= number <= r[2]
                    )
                    if (
                        result["field_tag"] == tag
                        and rule[3] == target
                        and rule[4] == result["bulletin"]
                    ):
                        units += 1
                        break
            correct_desk = units >= 2
            timely = bool(result and result["service"] == "guaranteed" and correct_desk)
            slip = units % 2
            expected["warehouse"][box] = (
                int(booking_clerk.links[box, "k"] in awarded)
                + int(booking_clerk.links[box, "r"] in awarded)
                + correct_desk
                + slip
                + 2 * timely
                + 6 * (timely and correct_desk and bool(slip))
            )
    for group, values in expected.items():
        items = score["items"][group]
        actual = {a["object"]: a["points"] for a in items}
        if len(items) != len(values) or actual != values:
            raise ValueError("Receipt crosscheck failed: " + group)
    return sum(len(v) for v in expected.values())
