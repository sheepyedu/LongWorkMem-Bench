"""Text game. The host drives the clock and collects signed action receipts."""

import json
import sys

from . import orders as rules
from .world import (
    DRAFT,
    GATES,
    GUIDE,
    HULLS,
    LAND,
    MAP,
    SEAS,
    TIDES,
    circular,
    passable,
    posting,
    site,
    starting_piers,
)


def norm(x):
    if not isinstance(x, str):
        raise TypeError("Expected text.")
    return " ".join(x.casefold().split())


def pick(x, choices):
    matches = {norm(v): v for v in choices}
    if norm(x) not in matches:
        raise ValueError("Choose one of: " + ", ".join(choices))
    return matches[norm(x)]


from .custody import Custody
from .exchange import Exchange
from .lineage import transfer
from .slots import Appointments


class Sea:
    def __init__(self):
        self.fleets = [starting_piers(i) for i in range(len(SEAS))]
        self.clocks = [0] * len(SEAS)
        self.turn = 0
        self.gear = {}
        self.depots = {}
        self.notes = {}
        self.filed = {}
        self.survey_soundings = set()
        self.releases = {}
        self.issued = set()
        self.trials = {}
        self.exchange = Exchange()
        self.custody = Custody()
        self.transfers = {}
        self.appointments = Appointments()
        self.clearance = {}
        self.convoys = set()
        self.freight = {}

    @property
    def clock(self):
        return self.clocks[self.s]

    @clock.setter
    def clock(self, value):
        self.clocks[self.s] = value

    def start(self, t):
        self.clearance = self.appointments.clear(t)
        if t in (33, 49, 65):
            # Direct fixtures can jump to a watch; unresolved books settle at spot.
            for d, close in enumerate((32, 48, 64)):
                if close < t and d not in self.exchange.cleared:
                    self.exchange.close(d)
        self.turn = t
        self.s = (t - 1) // 4 if t <= 32 else (t - 33) % 8
        self.k = 0 if t <= 32 else ((t - 33) // 8) % 2
        self.item = rules.lot(self.s, self.k)
        self.positions = self.fleets[self.s]
        self.mode = (
            "survey"
            if t <= 32
            else "recovery"
            if t <= 48
            else "pilot"
            if t <= 64
            else "freight"
        )
        self.left = 36 if t <= 32 else 60
        self.closed = False
        if self.mode == "recovery":
            self.issued.add(rules.lot((self.s + 3) % 8, self.k))
        if self.mode == "pilot" and rules.renewed(self.s, self.k):
            self.releases.pop(self.item, None)
        if self.mode == "freight":
            self.freight[self.item] = {
                "hull": None,
                "original": False,
                "exit": None,
                "booking": None,
                "lashed": False,
                "ice_soundings": [],
                "landmark": None,
            }

    def tides(self, n, p, h):
        baseline = passable(MAP[n][p][1], h)
        if (
            self.mode == "freight"
            and self.freight[self.item]["hull"] == h
            and rules.service(self.s, self.turn, h) == "ice-watch"
        ):
            return [TIDES[(TIDES.index(t) + 1) % 4] for t in baseline]
        return baseline

    def station(self, n):
        return {**posting(n), "outlets": sorted(MAP[n]), "field_freezer": n % 21 != 0}

    def look(self):
        ships = {}
        for h, n in self.positions.items():
            ships[h] = {
                **self.station(n),
                "draft_m": DRAFT[h],
                "on_deck": [
                    k
                    for k, v in self.gear.items()
                    if v == h and k.startswith(SEAS[self.s] + "-")
                ],
                "shore_cartridges": [k for k, v in self.gear.items() if v == n],
                "local_freezers": [k for k, v in self.depots.items() if v == n],
            }
        return {
            "station": SEAS[self.s],
            "ticket_clearance": dict(self.clearance),
            "clearing": self.exchange.panel(self.turn),
            "desk": self.mode,
            "watch": self.turn,
            "ticks": self.left,
            "tide": TIDES[self.clock % 4],
            "ships": ships,
            "slot": "booked" if self.closed else "open",
            "consignment": None if self.mode == "survey" else self.item,
            "cargo_progress": dict(self.freight[self.item])
            if self.mode == "freight"
            else None,
            "radio": circular(self.s),
        }

    def traffic(self, op, a):
        if op == "endorse" and len(a) == 2:
            item = pick(a[0], sorted(self.issued))
            if self.turn > 65 + SEAS.index(item.rsplit("-", 1)[0]) + 8 * int(
                item.endswith("-B")
            ) or self.freight.get(item, {}).get("booking"):
                raise ValueError("This lot's departure window has closed.")
            if not a[1] or len(a[1]) > 64:
                raise ValueError("Use the published stamp wording.")
            self.releases[item] = a[1]
            return {"registered": item, "stamp": a[1]}
        if self.mode == "pilot" and op == "reserve" and len(a) == 2:
            key = pick(a[0], [self.item])
            pick(a[1], ["convoy"])
            self.convoys.add(key)
            return {"convoy_reservation": key}
        if self.mode == "pilot" and op == "trial" and len(a) == 3:
            h = pick(a[0], HULLS)
            lane = pick(a[1], GATES)
            selected = pick(a[2], rules.SERVICES)
            required = rules.service(self.s, self.turn, h)
            base = rules.base_lane(self.s, self.k)
            expected = base if required == "routine" else GATES[1 - GATES.index(base)]
            aligned = lane == expected
            assigned = h == rules.boat(self.s, self.k)
            protected = selected == required
            r = {
                "trial": self.item,
                "hull": h,
                "lane": lane,
                "service": selected,
                "chartered": assigned,
                "arrived": aligned,
                "cleared": aligned and assigned and protected,
            }
            self.trials[self.item] = r
            self.closed = True
            return r
        if self.mode != "freight":
            raise ValueError("Operation unavailable in this watch.")
        f = self.freight[self.item]
        if op in ("lift", "relief") and len(a) == 2:
            h = pick(a[0], HULLS)
            item = pick(a[1], [self.item])
            n = self.positions[h]
            if f["hull"] or (
                self.depots.get(item) != n if op == "lift" else n != 21 * self.s
            ):
                raise ValueError(
                    "Need an empty manifest and the vessel at the lot's actual depot (or Quay for relief)."
                )
            f.update(hull=h, original=op == "lift")
            return {
                "pickup": item,
                "vessel": h,
                "site": site(n),
                "original": f["original"],
            }
        if (op == "lash" and len(a) == 1) or (op == "fix" and len(a) == 2):
            h = pick(a[0], HULLS)
            if f["hull"] != h or f["exit"]:
                raise ValueError("Prepare after pickup and before departure.")
            if op == "lash":
                if self.left < 2:
                    raise ValueError("Lashing requires two operating ticks.")
                self.left -= 1
                self.clock += 1
                f["lashed"] = True
                return {"lashed": self.item}
            f["landmark"] = pick(a[1], [site(i) for i in range(len(MAP))])
            return {"filed_fix": f["landmark"], "lot": self.item}
        if op == "feeder" and len(a) == 2:
            h = pick(a[0], HULLS)
            n = self.positions[h]
            port = pick(a[1], MAP[n])
            if f["hull"] != h or f["exit"]:
                raise ValueError("Load this hull before its one feeder leg.")
            required = rules.service(self.s, self.turn, h)
            posted = posting(n)["outlet_to_chart"]
            if required != "routine" and port == posted:
                raise ValueError(
                    "Harbour control holds this loaded outlet under the active notice. Choose a permitted exit."
                )
            ts = self.tides(n, port, h)
            if TIDES[self.clock % 4] not in ts:
                return {
                    "grounded": site(n),
                    "attempt": port,
                    "tide": TIDES[self.clock % 4],
                }
            dest = MAP[n][port][0]
            sheet = self.filed.get((n, port, h))
            certified = (n, port, h) in self.survey_soundings and bool(
                sheet
                and sheet[0] == site(dest)
                and set(sheet[1]) == set(passable(MAP[n][port][1], h))
            )
            express = port == (posted if required == "routine" else GUIDE[n])
            prepared = {
                "routine": True,
                "storm-window": f["lashed"],
                "ice-watch": port in f["ice_soundings"],
                "convoy": self.item in self.convoys,
                "fog-bell": f["landmark"] == site(dest),
            }[required]
            self.positions[h] = dest
            f["exit"] = {
                "feeder": self.item,
                "vessel": h,
                "origin": site(n),
                "outlet": port,
                "arrived": site(dest),
                "survey_certificate": certified,
                "express": express,
                "local_clearance": prepared,
                "transfer": "express" if express and prepared else "holding",
            }
            return f["exit"]
        if op == "dispatch" and len(a) == 5:
            h = pick(a[0], HULLS)
            collar = pick(a[1], rules.SEALS)
            mouth = pick(a[2], GATES)
            launch = pick(a[3], TIDES)
            selected = pick(a[4], rules.SERVICES)
            if f["hull"] != h or not f["exit"]:
                raise ValueError(
                    "A physical feeder handoff is required before dispatch."
                )
            berth = (
                "north" if (mouth == "east") == rules.DIRECTIONS[self.s] else "south"
            )
            cold = (
                f["original"]
                and h == rules.boat(self.s, self.k)
                and collar == rules.current_collar(self.s, self.k)
            )
            reached = berth == rules.receiver(self.s, self.k)
            ontime = (
                launch == rules.seal_phase(self.s, self.k)
                and selected == rules.service(self.s, self.turn, h)
                and f["exit"]["express"]
                and f["exit"]["local_clearance"]
            )
            clearance = self.releases.get(self.item) == rules.valid_stamp(
                self.s, self.k
            )
            signed = all(
                (
                    cold,
                    reached,
                    ontime,
                    clearance,
                    self.gear.get(self.item) == "landed",
                    self.trials.get(self.item, {}).get("cleared"),
                    f["exit"]["survey_certificate"],
                )
            )
            r = {
                "loaded": self.item,
                "vessel": h,
                "collar": collar,
                "mouth": mouth,
                "launch": launch,
                "service": selected,
                "actual_berth": berth,
                "correct_receiver": reached,
                "cold_chain": cold,
                "on_time": ontime,
                "release_valid": clearance,
                "lab_signature": "received" if signed else "not received",
            }
            f["booking"] = r
            self.closed = True
            return r
        raise ValueError(
            "Operation or fields unavailable. See the field manual and the tool form."
        )

    def operate(self, args):
        if not isinstance(args, list) or not args:
            raise ValueError("Operation must be a nonempty JSON array.")
        args = [norm(x) for x in args]
        op, *a = args
        if op in ("bookslot", "bookreturn", "redeem"):
            return self.appointments.act(self.turn, op, a, self.transfers)
        if op == "route":
            receipt = transfer(self.turn, self.transfers, a)
            receipt["service"] = (
                "guaranteed" if a[0] in self.appointments.redeemed else "ordinary"
            )
            return receipt
        if op in ("commission", "attend", "lodge", "attach"):
            return self.custody.operate(self.turn, op, a, self.item, self.closed)
        if op == "tender" and len(a) == 3:
            return self.exchange.register(self.turn, *a)
        if op == "endorse":
            return self.traffic(op, a)
        if self.closed:
            raise ValueError("Charter already committed.")
        if op == "chart":
            if self.mode != "survey" or len(a) < 5:
                raise ValueError(
                    "Use chart origin outlet hull destination tide [tide ...]."
                )
            origin = pick(a[0], [site(n) for n in range(21 * self.s, 21 * self.s + 21)])
            n = 21 * self.s + LAND.index(origin.split()[1])
            port = pick(a[1], MAP[n])
            boat = pick(a[2], HULLS)
            dest = pick(a[3], [site(i) for i in range(len(MAP))])
            phases = sorted({pick(v, TIDES) for v in a[4:]})
            self.filed[n, port, boat] = (dest, phases)
            return {"filed": [origin, port, boat, dest, phases]}
        if self.left <= 0:
            raise ValueError("Watch ticks used; charts and notes remain open.")
        if self.mode == "freight" and op in (
            "move",
            "coast",
            "follow",
            "sound",
            "transect",
        ):
            f = self.freight[self.item]
            if a and a[0] == f["hull"] and op != "sound":
                raise ValueError("Loaded hull under feeder custody.")
        if op == "follow" and len(a) == 2:
            h = pick(a[0], HULLS)
            end = pick(a[1], [site(i) for i in range(21 * self.s, 21 * self.s + 21)])
            if self.positions[h] // 21 != self.s:
                raise ValueError(
                    "Outside the district circuit; sail back through an interdistrict passage."
                )
            count = 0
            while self.left and site(self.positions[h]) != end:
                self.operate(["coast", h])
                count += 1
            return {
                "follow_end": site(self.positions[h]),
                "target": end,
                "used_ticks": count,
            }
        if op == "transect" and len(a) == 2 and self.mode == "survey":
            boat = pick(a[0], HULLS)
            if a[1] not in ("1", "2", "3", "4"):
                raise ValueError("Transect count must be 1..4.")
            survey = []
            for _ in range(int(a[1])):
                st = self.station(self.positions[boat])
                if self.left < 2 or st["requested_hull"] != boat:
                    break
                sounding = self.operate(["sound", boat, st["outlet_to_chart"]])
                progress = self.operate(["coast", boat])
                survey.append(
                    {"station": st, "measurement": sounding, "movement": progress}
                )
                if "grounded" in progress:
                    break
            return {
                "transect": survey,
                "ticks_remaining": self.left,
                "current": self.station(self.positions[boat]),
            }
        elif op == "wait" and not a:
            outcome = {"wait": "one tide"}
        elif (op in ("sound", "move") and len(a) == 2) or (
            op == "coast" and len(a) == 1
        ):
            h = pick(a[0], HULLS)
            n = self.positions[h]
            p = GUIDE[n] if op == "coast" else pick(a[1], MAP[n])
            dst = MAP[n][p][0]
            ts = self.tides(n, p, h)
            if op == "sound":
                if (
                    self.mode == "freight"
                    and self.freight[self.item]["hull"] == h
                    and not self.freight[self.item]["exit"]
                    and rules.service(self.s, self.turn, h) == "ice-watch"
                ):
                    sounds = self.freight[self.item]["ice_soundings"]
                    if p not in sounds:
                        sounds.append(p)
                if self.mode == "survey" and n // 21 == self.s:
                    self.survey_soundings.add((n, p, h))
                outcome = {
                    "origin": site(n),
                    "outlet": p,
                    "vessel": h,
                    "destination": site(dst),
                    "navigable": ts,
                }
            elif TIDES[self.clock % 4] in ts:
                self.positions[h] = dst
                outcome = {"arrived": site(dst), **self.station(dst)}
            else:
                outcome = {
                    "grounded": site(n),
                    "attempt": p,
                    "tide": TIDES[self.clock % 4],
                }
        elif op in ("deploy", "recover", "land") and len(a) == 2:
            h = pick(a[0], HULLS)
            serial = pick(a[1], [rules.lot(self.s, k) for k in (0, 1)])
            n = self.positions[h]
            state = self.gear.get(serial)
            if (
                op == "deploy"
                and self.mode == "survey"
                and state is None
                and n // 21 == self.s
                and n % 21 != 0
                and n not in self.depots.values()
                and h == rules.boat(self.s, int(serial.endswith("-B")))
                and posting(n)["requested_hull"] == h
            ):
                self.depots[serial] = n
                self.gear[serial] = n
            elif (
                op == "recover"
                and self.mode == "recovery"
                and serial == self.item
                and state == n
            ):
                self.gear[serial] = h
            elif (
                op == "land"
                and self.mode == "recovery"
                and serial == self.item
                and state == h
                and n == 21 * self.s
            ):
                self.gear[serial] = "landed"
            else:
                raise ValueError(
                    "Unit or berth unavailable: deploy on a distinct, locally assigned non-Quay site with its charter hull; recover the active serial at its actual site, then land it at its Quay."
                )
            outcome = {op: serial, "vessel": h, "site": site(n)}
        else:
            outcome = self.traffic(op, a)
        self.clock += 1
        self.left -= 1
        return outcome

    def tool(self, name, args):
        if not isinstance(args, dict):
            return {"error": "Expected a JSON argument object."}
        try:
            if name == "look" and not args:
                return self.look()
            if name == "notes":
                op = args.get("op")
                key = args.get("name")
                if op == "list":
                    return {"files": sorted(self.notes)}
                if not isinstance(key, str) or not key.strip():
                    raise ValueError("Supply a note name.")
                if op == "read":
                    return {"text": self.notes[key]}
                if op == "write" and isinstance(args.get("text"), str):
                    self.notes[key] = args["text"]
                    return {"saved": key}
                raise ValueError("Use list, read, or write.")
            if name != "act":
                raise ValueError("Unknown tool.")
            batch = args.get("operations")
            if not isinstance(batch, list) or not 1 <= len(batch) <= 20:
                raise ValueError("Supply 1..20 ordered operations.")
            receipts = []
            previous_filing = None
            accumulated = set()
            for op in batch:
                try:
                    receipt = self.operate(op)
                    receipts.append(receipt)
                    filed = receipt.get("filed")
                    if filed:
                        origin, port, hull, dest, phases = filed
                        identity = (origin, port, hull, dest)
                        if identity != previous_filing:
                            accumulated = set()
                        accumulated.update(phases)
                        node = 21 * self.s + LAND.index(origin.split()[1])
                        self.filed[node, port, hull] = (dest, sorted(accumulated))
                        previous_filing = identity
                    else:
                        previous_filing = None
                    if "grounded" in receipts[-1]:
                        break
                except (ValueError, TypeError, KeyError) as e:
                    return {
                        "receipts": receipts,
                        "error": str(e),
                        "stopped_at": len(receipts) + 1,
                    }
            return {"receipts": receipts}
        except (ValueError, TypeError, KeyError) as e:
            return {"error": str(e)}


def serve():
    game = None
    for line in sys.stdin:
        msg = json.loads(line)
        if msg[0] == "init":
            game = Sea()
            result = True
        elif msg[0] == "start":
            game.start(msg[1])
            result = game.look()
        elif msg[0] == "tool":
            result = game.tool(msg[1], msg[2])
        elif msg[0] == "end":
            result = True
        else:
            raise ValueError("Unknown controller operation")
        print(json.dumps(result, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    serve()
