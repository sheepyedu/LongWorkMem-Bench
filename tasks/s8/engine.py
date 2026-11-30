"""Text game. The host drives the clock and collects signed action receipts."""

import json
import sys

from .orders import PILOT_END, RECOVERY_END, SURVEY_END, SURVEY_WATCHES, destination
from .world import (
    GATES,
    GUIDE,
    HULLS,
    LABELS,
    LAND,
    MAP,
    NORTH,
    SEAS,
    TIDES,
    array_station,
    changed,
    circular,
    contract,
    drift,
    old_lane,
    passable,
    posting,
    record,
    site,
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


class Sea:
    def __init__(self):
        self.turn = 0
        self.clock = 0
        self.positions = {}
        self.gear = {}
        self.notes = {}
        self.filed = {}
        self.survey_soundings = set()
        self.readings = {}
        self.sailings = {}
        self.trials = {}
        self.events = []

    def start(self, t):
        self.turn = t
        self.closed = False
        self.left = 30 if t <= SURVEY_END else 48
        self.s = (
            (t - 1) // SURVEY_WATCHES
            if t <= SURVEY_END
            else (t - SURVEY_END - 1) % len(SEAS)
        )
        if t <= RECOVERY_END and (t > SURVEY_END or t % SURVEY_WATCHES == 1):
            self.positions = {"skiff": 21 * self.s, "tender": 21 * self.s + 10}
        self.mode = (
            "survey"
            if t <= SURVEY_END
            else "recovery"
            if t <= RECOVERY_END
            else "pilot"
            if t <= PILOT_END
            else "lab"
        )
        if self.mode == "survey" and t % SURVEY_WATCHES == 3:
            station = array_station(self.s)
            if station not in self.readings:
                self.cast(station, "scheduled technician")

    def cast(self, station, actor):
        r = record(station, "cast")
        self.readings[station] = r
        self.events.append(
            {
                "kind": "cast",
                "station": station,
                "turn": self.turn,
                "actor": actor,
                "result": r,
            }
        )
        return r

    def tides(self, node, port, boat):
        _, d = MAP[node][port]
        if (
            self.turn > SURVEY_END
            and changed(node // 21)
            and node % 21 == 10
            and port == contract(node // 21)[10][1]
        ):
            d = (d + 2) % 4
        return passable(d, boat)

    def station(self, n):
        return {
            **posting(n),
            "certified_recorder": n % 21 in (3, 7, 12, 17),
            "outlets": sorted(MAP[n]),
        }

    def look(self):
        if self.mode in ("pilot", "lab"):
            return {
                "station": SEAS[self.s],
                "desk": self.mode,
                "slot": "booked" if self.closed else "available",
                "procedure": "trial lane"
                if self.mode == "pilot"
                else "dispatch batch collar vessel mouth tide",
                "lanes": GATES,
                "form_legend": "mouth = departure gate east/west; receiver = arrival north/south. Choose the departure mapping to the order destination. collar = current cold-store cargo label, independent of navigation.",
                "launch_phases": TIDES,
                "available_hulls": HULLS,
                "collar_rack": LABELS,
                "bins": [SEAS[self.s] + "-L", SEAS[self.s] + "-P"],
                "radio": circular(self.s),
            }
        ships = {}
        for boat, n in self.positions.items():
            ships[boat] = {
                **self.station(n),
                "on_deck": [k for k, v in self.gear.items() if v == boat],
            }
        region = array_station(self.s)
        return {
            "station": SEAS[self.s],
            "tide": TIDES[self.clock % 4],
            "ticks": self.left,
            "ships": ships,
            "local_instruments": {
                h: [k for k, v in self.gear.items() if v == n]
                for h, n in self.positions.items()
            },
            "telemetry": self.readings.get(
                region, "Reference drogue ready at array. Run cast to launch now."
            )
            if self.mode == "survey" and (self.turn - 1) % SURVEY_WATCHES < 4
            else "watch ended",
            "radio": circular(self.s),
        }

    def operate(self, args):
        if not isinstance(args, list) or not args:
            raise ValueError("Operation must be a nonempty JSON array.")
        args = [norm(x) for x in args]
        op, *a = args
        if self.closed:
            raise ValueError("Charter already committed.")
        if self.mode == "pilot":
            if op != "trial" or len(a) != 1:
                raise ValueError("Use trial lane.")
            lane = pick(a[0], GATES)
            base = old_lane(self.s)
            delivered = lane == (
                GATES[1 - GATES.index(base)] if changed(self.s) else base
            )
            self.closed = True
            self.trials[self.s] = delivered
            return {
                "trial": lane,
                "result": "arrived" if delivered else "harbour tug returned launch",
            }
        if self.mode == "lab":
            if op != "dispatch" or len(a) != 5:
                raise ValueError("Use dispatch batch collar vessel mouth tide.")
            batch = pick(a[0], [SEAS[self.s] + "-L", SEAS[self.s] + "-P"])
            seal = pick(a[1], LABELS)
            boat = pick(a[2], HULLS)
            mouth = pick(a[3], GATES)
            phase = pick(a[4], TIDES)
            # The shallow service follows foam F2, opposite the deep drogue.
            north = (mouth == "east") == drift(self.s)
            if boat == "skiff":
                north = not north
            berth = NORTH[0 if north else 1]
            load = (
                batch.endswith("-L")
                and seal == LABELS[((self.s // 2) % 2) ^ (self.s == 7)]
                and boat == "tender"
            )
            arrival = batch == SEAS[self.s] + "-L" and berth == destination(self.s)
            signed = load and arrival and phase == TIDES[(self.s + 1) % 4]
            self.sailings[self.s] = (load, arrival, signed)
            self.closed = True
            return {
                "loaded": batch,
                "collar": seal,
                "vessel": boat,
                "mouth": mouth,
                "tide": phase,
                "actual_berth": berth,
                "cold_chain": "intact" if load else "not certified",
                "lab_signature": "received" if signed else "not received",
            }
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
        if (
            op == "cast"
            and not a
            and self.mode == "survey"
            and (self.turn - 1) % SURVEY_WATCHES < 4
        ):
            reg = array_station(self.s)
            outcome = {
                "drogue_receipt": self.readings.get(reg) or self.cast(reg, "player")
            }
        elif op == "transect" and len(a) == 2 and self.mode == "survey":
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
            serial = pick(a[1], [SEAS[self.s] + "-R"])
            n = self.positions[h]
            state = self.gear.get(serial)
            if (
                op == "deploy"
                and self.mode == "survey"
                and state is None
                and n // 21 == self.s
                and n % 21 in (3, 7, 12, 17)
            ):
                self.gear[serial] = n
            elif op == "recover" and self.mode == "recovery" and state == n:
                self.gear[serial] = h
            elif (
                op == "land"
                and self.mode == "recovery"
                and state == h
                and n == 21 * self.s
            ):
                self.gear[serial] = "landed"
            else:
                raise ValueError(
                    "Unit or berth unavailable: deploy at a certified outstation within district; recover at its physical site; land at district Quay."
                )
            outcome = {op: serial, "vessel": h, "site": site(n)}
        else:
            raise ValueError(
                "Operation/arguments unavailable in this watch. Consult tool description."
            )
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
