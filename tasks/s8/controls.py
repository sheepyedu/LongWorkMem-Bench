"""Deterministic reference that receives only the same orders, panels and receipts as a player."""

import re

from . import assignment
from . import exchange as ex
from .engine import Sea
from .orders import TOTAL, prompt


def navigate(
    watches,
    look,
    act,
    *,
    routine_pilots=False,
    skip_release=False,
    skip_preparation=False,
    omit_escape_sheets=False,
    ignore_revisions=False,
    alternate_sites=False,
    procurement="optimal",
    witness_policy="complete",
):
    registry = {}
    currents = {}
    warnings = {}
    placements = {}
    downstream = {}
    skipped_sites = {}
    lanes = {"east": "west", "west": "east"}

    def file(h, ret):
        act(
            [
                "chart",
                ret["origin"],
                ret["outlet"],
                h,
                ret["destination"],
                *ret["navigable"],
            ]
        )

    offers = {}
    docks = {}
    last_awards = {}
    from .lineage_reference import WarehouseClerk
    from .slot_reference import BookingClerk

    bookings = BookingClerk()
    warehouse = WarehouseClerk()
    diary = {}
    for t, brief in watches:
        bookings.ingest(brief)
        bookings.receipts.update(look()["ticket_clearance"])
        for draft in bookings.reserve(brief):
            act(draft)
        warehouse.ingest(brief)
        for cmd in warehouse.instructions(brief):
            box = cmd[1]
            act(
                [
                    "redeem",
                    box,
                    bookings.receipts[bookings.links[box, "k"]],
                    bookings.receipts[bookings.links[box, "r"]],
                ]
            )
            act(cmd)
        for ticket, key, instrument, start, archive in re.findall(
            r"Field order (QC-\d+) for ([\w/-]+): book (\w+), field window starts (\d+); archive window starts (\d+)",
            brief,
        ):
            diary[ticket] = {
                "case": key,
                "docket": ticket,
                "kind": instrument,
                "original": int(start),
                "due": int(start),
                "archive": int(archive),
            }
        for ticket, inspector, registrar, panel in re.findall(
            r"Routing (QC-\d+): inspector (\w+); registrar (\w+); result panel (\w+)",
            brief,
        ):
            diary[ticket].update(inspector=inspector, registrar=registrar, panel=panel)
        for ticket, shift in re.findall(
            r"Roster (QC-\d+): move field start by ([+-]\d+)", brief
        ):
            diary[ticket]["due"] = diary[ticket]["original"] + int(shift)
        look_lot = look()["consignment"] if t >= 65 else None
        for r in diary.values():
            key = r["case"]
            if t == r["due"] - 4 and witness_policy == "complete":
                act(["commission", key, r["inspector"], r["docket"]])
            if t == r["due"] and witness_policy == "complete":
                r["return"] = act(["attend", key, r["inspector"], r["kind"]])[
                    "field_return"
                ]
            if t == r["archive"] and witness_policy != "ignore":
                r["document"] = act(
                    ["lodge", key, r["registrar"], r.get("return", "duplicate")]
                )["archive_return"]
            if t >= 65 and look_lot == key.split("/")[0] and "document" in r:
                act(["attach", key, r["document"], r["panel"]])
        public = look()["clearing"]
        for awards in public["final_awards"].values():
            last_awards = {k: v["slot"] for k, v in awards.items()}
            offers = {}
        for desk, key, prices in re.findall(
            r"(store|assay|ferry) offer (\w+-[AB]/\w+): ([^.]+)\.", brief
        ):
            entries = re.findall(r"([a-z]+-[1-6])=(\d+)@T(\d+)", prices)
            offers[key] = {ex.SLOTS.index(slot): int(v) for slot, v, bay in entries}
            docks[key] = {
                ex.SLOTS.index(slot): int(bay) - 1 for slot, v, bay in entries
            }
        for desk, key, slot, price, new_bay in re.findall(
            r"(store|assay|ferry) amendment (\w+-[AB]/\w+): ([a-z]+-[1-6]) now (\d+), receiving watch T(\d+)",
            brief,
        ):
            offers[key][ex.SLOTS.index(slot)] = int(price)
            docks[key][ex.SLOTS.index(slot)] = int(new_bay) - 1
        if t in ex.CLOSE:
            rows = []
            for key in ex.LOTS:
                old = last_awards.get(key, "spot")
                row = {
                    j: (
                        v - ex.REBATE
                        if old != "spot"
                        and ex.network(ex.SLOTS.index(old)) == ex.network(j)
                        else v
                    )
                    for j, v in offers[key].items()
                }
                rows.append(row)
            if procurement == "optimal":
                slots = assignment.joint_cheapest(rows, [docks[key] for key in ex.LOTS])
            elif procurement == "carrier_only":
                slots = assignment.cheapest(rows)
            elif procurement == "local":
                slots = [min(r, key=r.get) for r in rows]
            elif procurement == "greedy":
                slots = []
                taken = set()
                reserved = set()
                for i, row in enumerate(rows):
                    j = min(
                        (
                            v
                            for v in row
                            if v not in taken and docks[ex.LOTS[i]][v] not in reserved
                        ),
                        key=row.get,
                        default=-1,
                    )
                    if j >= 0:
                        reserved.add(docks[ex.LOTS[i]][j])
                    slots.append(j)
                    taken.add(j)
            else:
                raise ValueError("Unknown reference procurement policy")
            for key, j in zip(ex.LOTS, slots, strict=True):
                act(
                    [
                        "tender",
                        ex.DESKS[ex.CLOSE.index(t)],
                        key,
                        ex.SLOTS[j] if j >= 0 else "spot",
                    ]
                )

        panel = look()
        sea = panel["station"]
        item = panel["consignment"]
        if t <= 32:
            i = (t - 1) % 4
            if i == 0:
                for key, h, c, p, l in re.findall(
                    r"(\w+-[AB]) uses (\w+), collar (\w+), scheduled launch (\w+), original offshore pilot lane (\w+)",
                    brief,
                ):
                    registry[key] = [h, c, p, l]
            if i == 1:
                reg, recv = re.search(
                    r"telemetry from (\w+) gauge:.*east arrived (north|south)", brief
                ).groups()
                currents[reg] = recv
            # Each vessel owns five or six contiguous postings; cover two per watch.
            for h in panel["ships"]:
                for _ in range(2):
                    st = look()["ships"][h]
                    if st["requested_hull"] != h:
                        break
                    if look()["ticks"] < 8:
                        break
                    n = st["site"]
                    r = act(["sound", h, st["outlet_to_chart"]])
                    file(h, r)
                    for code in (sea + "-A", sea + "-B"):
                        if (
                            registry[code][0] == h
                            and code not in placements
                            and st["field_freezer"]
                        ):
                            if (
                                alternate_sites
                                and skipped_sites.setdefault(code, n) == n
                            ):
                                continue
                            act(["deploy", h, code])
                            placements[code] = (
                                n,
                                st["outlet_to_chart"],
                                st["white_pennant"],
                            )
                            backup = act(["sound", h, st["white_pennant"]])
                            downstream[code] = backup["destination"]
                            if not omit_escape_sheets:
                                file(h, backup)
                    while "grounded" in act(["coast", h]):
                        pass
        elif t <= 48:
            key, stamp = re.search(
                r"for (\w+-[AB]).*?release stamp (\w+)", brief
            ).groups()
            if not skip_release:
                act(["endorse", key, stamp])
            expiry = "73–80" if "73–80" in brief else "49–72"
            hit = re.search(r"applies to (\w+) only.*?service ([\w-]+)\.", brief)
            warnings[sea, expiry] = hit.groups() if hit else (None, "routine")
            act(["follow", "skiff", placements[item][0]])
            act(["recover", "skiff", item])
            act(["follow", "skiff", sea + " Quay"])
            act(["land", "skiff", item])
        else:
            r = registry[item]
            reg = re.search(r"file ([\w-]+) effective now", brief)
            if reg and not skip_release and not ignore_revisions:
                act(["endorse", item, reg[1]])
            for field, pattern in [
                (1, r"collar now (\w+)"),
                (2, r"launch now at (\w+)"),
            ]:
                m = re.search(pattern, brief)
                if m and not ignore_revisions:
                    r[field] = m[1]
            h, c, p, l = r
            scope, svc = warnings[sea, "49–72" if t <= 72 else "73–80"]
            active = h == scope and not (routine_pilots and t <= 64)
            service = svc if active else "routine"
            if t <= 64:
                freight_scope, freight_service = warnings[
                    sea, "49–72" if item.endswith("-A") else "73–80"
                ]
                if (
                    not skip_preparation
                    and h == freight_scope
                    and freight_service == "convoy"
                ):
                    act(["reserve", item, "convoy"])
                act(["trial", h, lanes[l] if active else l, service])
            else:
                place, normal, reserve = placements[item]
                act(["follow", h, place])
                act(["lift", h, item])
                port = reserve if active else normal
                if not skip_preparation:
                    if service == "storm-window":
                        act(["lash", h])
                    if service == "ice-watch":
                        act(["sound", h, port])
                    if service == "fog-bell":
                        act(["fix", h, downstream[item]])
                while "grounded" in act(["feeder", h, port]):
                    pass
                target = re.search(r"to the (north|south) receiver", brief)[1]
                act(
                    [
                        "dispatch",
                        h,
                        c,
                        "east" if target == currents[sea] else "west",
                        p,
                        service,
                    ]
                )


def reference(*, omit_customer_actions=(), **kwargs):
    """Optionally withhold receiving bookings or clearances while completing other duties."""
    omitted = set(omit_customer_actions)
    if not omitted.issubset({"bookreturn", "redeem"}):
        raise ValueError("Unknown customer action for the reference control")
    if "bookreturn" in omitted and "redeem" not in omitted:
        raise ValueError("Expedited transfer requires a receiving booking")
    g = Sea()

    def watches():
        for t in range(1, TOTAL + 1):
            g.start(t)
            yield t, prompt(t)

    def act(args):
        if args[0] in omitted:
            return {}
        out = g.tool("act", {"operations": [args]})
        if "error" in out:
            raise ValueError((g.turn, args, out))
        return out["receipts"][0]

    navigate(watches(), g.look, act, **kwargs)
    return g


if __name__ == "__main__":
    import json

    from .grade import evaluate

    print(json.dumps(evaluate(reference()), indent=2))
