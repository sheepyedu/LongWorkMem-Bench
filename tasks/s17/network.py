"""Physical track, construction, rolling-stock allocation, and common preview."""

from dataclasses import dataclass
from math import ceil
import re

from .scenario import OPEN_BUDGET, PORTALS, PREBUILT, UPGRADES, bend, crossed, edge_key, length, segments

CANAL_EDGE = edge_key("C03", "E01")
LINE_ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,15}\Z")


class OrderError(ValueError):
    pass


@dataclass(frozen=True)
class Track:
    distance: int
    waters: tuple
    permits: int
    portal: str | None = None
    opened: int = 1


@dataclass(frozen=True)
class Line:
    path: tuple
    loop: bool


@dataclass(frozen=True)
class Plan:
    trains: tuple
    cars: int
    bias: str
    short: tuple | None = None
    express: tuple | None = None


@dataclass(frozen=True)
class Service:
    key: str
    line: str
    path: tuple
    stops: tuple
    loop: bool
    fast: bool
    cars: int
    trains: tuple
    bias: str


class Network:
    def __init__(self, scenario):
        self.scenario = scenario
        self.tracks = {}
        for a, b in PREBUILT:
            u, v = scenario.stations[a], scenario.stations[b]
            waters = crossed(u, v)
            self.tracks[edge_key(a, b)] = Track(length(u, v), waters, len(waters))
        self.initial_construction = sum(t.distance for t in self.tracks.values())
        self.lines = {}
        self.plans = {}
        self.gates = {}
        self.hubs = set()
        self.portals = {}
        self.line_slots = 3
        self.permits = 0
        self.cars = 2
        self.hub_kits = 0
        self.fleet = {f"T{i:02}": False for i in range(1, 5)}
        self.budget = OPEN_BUDGET
        self.next_refund = 0
        self.returned_permits = 0
        self.construction = 0
        self.retired = 0
        self.closed_am = set()
        self.upgrades = []

    def clone(self):
        trial = Network(self.scenario)
        for name, value in vars(self).items():
            if isinstance(value, (dict, list, set)):
                value = value.copy()
            setattr(trial, name, value)
        return trial

    def begin_week(self, week):
        if week > 1:
            self.budget = OPEN_BUDGET + self.next_refund
            self.permits += self.returned_permits
            self.next_refund = self.returned_permits = 0
        self.closed_am.clear()

    def upgrade(self, upgrade):
        if upgrade not in UPGRADES:
            raise OrderError("Choose one of the listed upgrades.")
        if upgrade == "line" and self.line_slots == 7:
            raise OrderError("The line slot limit is seven.")
        new_id = f"T{len(self.fleet) + 1:02}"
        self.fleet[new_id] = False
        if upgrade == "line":
            self.line_slots += 1
        elif upgrade == "tunnels":
            self.permits += 2
        elif upgrade == "carriages":
            self.cars += 2
        elif upgrade == "interchange":
            self.hub_kits += 1
        elif upgrade == "express":
            self.fleet[f"T{len(self.fleet) + 1:02}"] = True
            self.cars += 1
        self.upgrades.append(upgrade)

    def charge(self, amount):
        if self.budget < amount:
            raise OrderError("The current construction budget is insufficient for the batch.")
        self.budget -= amount
        self.construction += amount

    def _reserve(self, name, week):
        if name not in PORTALS or name in self.portals:
            raise OrderError("Choose an uncommissioned East Canal work portal.")
        if self.portals and week < 9:
            raise OrderError("The East Canal work site can stage one portal before Week 9.")
        if not self.permits:
            raise OrderError("A free crossing permit is required.")
        self.charge(65)
        self.portals[name] = week + 2
        self.permits -= 1

    def _portal_for_track(self, requested, week):
        available = [name for name, opening in sorted(self.portals.items()) if opening <= week]
        if requested is not None:
            opening = self.portals.get(requested)
            if opening is None:
                raise OrderError(f"{requested} has no work reservation. Reserve it or choose a commissioned portal.")
            if opening > week:
                raise OrderError(f"{requested} commissions at Week {opening}; the current week is {week}.")
            return requested
        if len(available) == 1:
            return available[0]
        if available:
            choices = " or ".join(available)
            raise OrderError(f"The C03–E01 alignment has multiple commissioned portals. Specify the portal field as {choices}.")
        if self.portals:
            waiting = ", ".join(f"{name} in Week {opening}" for name, opening in sorted(self.portals.items()))
            raise OrderError(f"No C03–E01 portal is commissioned yet. Scheduled: {waiting}.")
        raise OrderError("C03–E01 needs a work reservation. In PLAN use the portal op two weeks before building the track.")

    def _route(self, order, active, week):
        line, path = order.get("line"), tuple(order.get("path", ()))
        loop, portal = order.get("loop", False), order.get("portal")
        if not line or not LINE_ID.fullmatch(line):
            raise OrderError("Provide a stable line ID.")
        if not path:
            if set(order) != {"op", "line", "path"} or line not in self.lines:
                raise OrderError("An empty path retires an existing service.")
            del self.lines[line]
            self.plans.pop(line, None)
            return
        if len(path) < (3 if loop else 2) or len(set(path)) != len(path):
            raise OrderError("A path needs distinct stops. Close a loop using loop=true.")
        if any(p not in active for p in path):
            raise OrderError("Every route stop must already be open.")
        if line not in self.lines and len(self.lines) >= self.line_slots:
            raise OrderError("The network has no free line slot.")
        found_canal = False
        for a, b in segments(path, loop):
            key = edge_key(a, b)
            found_canal |= key == CANAL_EDGE
            if key in self.tracks:
                if key == CANAL_EDGE and portal and self.tracks[key].portal != portal:
                    raise OrderError("The East Canal edge already belongs to another portal.")
                continue
            u, v = active[a], active[b]
            waters = crossed(u, v)
            count = len(waters)
            distance = length(u, v)
            cross_portal = None
            if "East Canal" in waters:
                if key != CANAL_EDGE:
                    raise OrderError("The East Canal rail alignment connects C03 and E01.")
                cross_portal = self._portal_for_track(portal, week)
                distance += 12 if cross_portal == "Heron" else 25
                count -= 1
            if count > self.permits:
                raise OrderError("The track crosses more waterways than the available permits.")
            self.charge(distance)
            self.permits -= count
            self.tracks[key] = Track(distance, waters, count, cross_portal, week)
        if portal and not found_canal:
            raise OrderError("A portal applies only to a route using C03–E01.")
        self.lines[line] = Line(path, loop)
        existing = self.plans.get(line)
        if existing and (
            (existing.short and (loop or any(k not in path for k in existing.short[:2]))) or
            (existing.express and (loop or existing.express[0] != path[0] or existing.express[-1] != path[-1] or
                                  tuple(p for p in path if p in existing.express) != existing.express)) or
            (any(self.fleet[t] for t in existing.trains) and self.acute(path, loop))
        ):
            # The existing trains remain physically where they are. Stage an
            # ordinary schedule afresh if the route no longer supports it.
            self.plans.pop(line, None)

    def _remove_track(self, order):
        a, b = order.get("a"), order.get("b")
        if not a or not b:
            raise OrderError("Name both endpoints of the track to retire.")
        key = edge_key(a, b)
        if key not in self.tracks:
            raise OrderError("The named track is not built.")
        track = self.tracks.pop(key)
        self.retired += track.distance
        self.next_refund += track.distance // 2
        self.returned_permits += track.permits
        self.closed_am.update(key)

    def topology(self, actions, active, week):
        next_net = self.clone()
        for order in actions:
            op = order["op"]
            form = {"line": ({"op", "line", "path"}, {"loop", "portal"}),
                    "retire_track": ({"op", "a", "b"}, set()),
                    "portal": ({"op", "portal"}, set()),
                    "interchange": ({"op", "station"}, set())}[op]
            need, optional = form
            if need - set(order) or set(order) - need - optional:
                raise OrderError(f"Unexpected or missing fields for {op}.")
            if op == "line":
                next_net._route(order, active, week)
            elif op == "retire_track":
                next_net._remove_track(order)
            elif op == "portal":
                next_net._reserve(order["portal"], week)
            else:
                stop = order["station"]
                if stop not in active or stop in next_net.hubs or not next_net.hub_kits:
                    raise OrderError("An open ordinary station and a free interchange kit are required.")
                next_net.hub_kits -= 1
                next_net.hubs.add(stop)
        if any(edge_key(a, b) not in next_net.tracks for line in next_net.lines.values()
               for a, b in segments(line.path, line.loop)):
            raise OrderError("Retired tracks must be removed from every service using them in the same batch.")
        return next_net

    def acute(self, path, loop=False):
        sequence = (path[-1], *path, path[0]) if loop else path
        s = self.scenario.stations
        return [b for a, b, c in zip(sequence, sequence[1:], sequence[2:]) if bend(s[a], s[b], s[c])]

    def dispatch(self, orders, active):
        next_net = self.clone()
        seen = set()
        for order in orders:
            if "station" in order:
                if set(order) != {"station", "gate"} or order["station"] not in active:
                    raise OrderError("A gate order needs station and gate mode.")
                next_net.gates[order["station"]] = order["gate"]
                continue
            if "line" not in order or "trains" not in order or "gate" in order:
                raise OrderError("A fleet assignment needs line and trains.")
            line = order["line"]
            if line in seen or line not in next_net.lines:
                raise OrderError("Each assigned service must be built and appear once.")
            seen.add(line)
            cfg = next_net.lines[line]
            trains = tuple(order["trains"])
            if any(t not in self.fleet for t in trains):
                raise OrderError("Assign only named trains in the available roster.")
            if not trains:
                next_net.plans.pop(line, None)
                continue
            cars = order.get("cars", 0)
            bias = order.get("bias", "even")
            short = None
            if draft := order.get("short"):
                a, b, scale = draft["a"], draft["b"], draft["trains"]
                if (cfg.loop or a not in cfg.path or b not in cfg.path or a == b or scale >= len(trains)
                        or not (active[a].turnback and active[b].turnback)):
                    raise OrderError("Short turn needs two designated turnbacks, a non-loop path and a full-route train.")
                short = (a, b, scale)
            express = tuple(order["express_stops"]) if "express_stops" in order else None
            fast = [t for t in trains if next_net.fleet[t]]
            if fast and (cars > 2 or next_net.acute(cfg.path, cfg.loop)):
                raise OrderError("An Express needs no acute physical bends and at most two carriages.")
            if express and (not fast or short or cfg.loop or len(express) < 2 or any(p not in cfg.path for p in express)
                            or tuple(p for p in cfg.path if p in express) != express
                            or express[0] != cfg.path[0] or express[-1] != cfg.path[-1]):
                raise OrderError("Express stops must include both termini and follow a non-loop physical route without short turns.")
            next_net.plans[line] = Plan(trains, cars, bias, short, express)
        allocated = [t for p in next_net.plans.values() for t in p.trains]
        if len(set(allocated)) != len(allocated):
            raise OrderError("One physical train cannot operate two services.")
        if sum(len(p.trains) * p.cars for p in next_net.plans.values()) > self.cars:
            raise OrderError("The total carriage assignment exceeds inventory.")
        return next_net

    def services(self):
        out = []
        for name, plan in sorted(self.plans.items()):
            config = self.lines[name]
            path, loop = config.path, config.loop
            split = plan.short[2] if plan.short else 0
            main = plan.trains[:-split] if split else plan.trains
            for fast in (False, True):
                trains = tuple(t for t in main if self.fleet[t] == fast)
                if trains:
                    stops = plan.express if fast and plan.express else path
                    out.append(Service(name + ("/express" if fast else "/local"), name, path, stops, loop, fast,
                                       plan.cars, trains, plan.bias))
            if split:
                a, b, _ = plan.short
                i, j = sorted((path.index(a), path.index(b)))
                partial = path[i:j + 1]
                for fast in (False, True):
                    local = tuple(t for t in plan.trains[-split:] if self.fleet[t] == fast)
                    if local:
                        out.append(Service(name + ("/short-express" if fast else "/short"), name, partial, partial,
                                           False, fast, plan.cars, local, plan.bias))
        return out

    def status(self):
        return {"line_slots": self.line_slots, "crossing_permits": self.permits, "interchange_kits": self.hub_kits,
                "carriages": self.cars, "free_carriages": self.cars - sum(len(p.trains) * p.cars for p in self.plans.values()),
                "construction_tenths": self.budget, "portals": dict(self.portals),
                "train_stock": {t: "express" if fast else "standard" for t, fast in self.fleet.items()}}

    def timetable(self, week, phase):
        factors = {}
        for pair, track in self.tracks.items():
            u, v = (self.scenario.stations[p] for p in pair)
            closed = phase == "AM" and bool(set(pair) & self.closed_am)
            factors[pair] = 0 if closed else self.scenario.speed_percent(week, u, v, track.waters, track.portal)
        return factors

    def preview(self, week, phase):
        factors = self.timetable(week, phase)
        occupiers = {}
        for line, definition in self.lines.items():
            for stop in definition.path:
                occupiers.setdefault(stop, set()).add(line)
        crowded = sorted(s for s, lines in occupiers.items() if len(lines) >= (5 if s in self.hubs else 3))

        def estimate(path, loop, stops, fast, cars, trains):
            edges = [edge_key(a, b) for a, b in segments(path, loop)]
            blocked = [list(e) for e in edges if not factors[e]]
            acute = self.acute(path, loop)
            if blocked:
                travel = headway = None
                seats = 0
            else:
                ride = sum(leg_ticks(self.tracks[e], factors[e], fast) for e in edges)
                dwell = sum((2 if cars else 1) + (4 if stop in crowded else 0) for stop in stops)
                travel = ride + dwell + (0 if fast else len(acute) * 3)
                interval = travel * (1 if loop else 2) + 4
                headway = ceil(interval / trains) / 2 if trains else None
                seats = trains * (60 * (1 + cars)) * 120 // interval
            return {"acute_stops": acute, "blocked_edges": blocked,
                    "nominal_one_way_minutes": travel / 2 if travel is not None else None,
                    "nominal_headway_minutes": headway, "nominal_seats_per_hour": seats}

        report = []
        for name, route in sorted(self.lines.items()):
            plan = self.plans.get(name)
            num = len(plan.trains) if plan else 0
            base = estimate(route.path, route.loop, route.path, False, plan.cars if plan else 0, num)
            report.append({"line": name, "path": list(route.path), "loop": route.loop, "trains": num, **base})
        patterns = [{"pattern": s.key, "path": list(s.path), "stops": list(s.stops), "trains": list(s.trains),
                     **estimate(s.path, s.loop, s.stops, s.fast, s.cars, len(s.trains))} for s in self.services()]
        return {"lines": report, "patterns": patterns, "crowded_junctions": crowded, "resources": self.status(),
                "installed_crossings": [{"a": a, "b": b, "waterways": list(track.waters), "portal": track.portal,
                                         "percent": factors[a, b]}
                                        for (a, b), track in sorted(self.tracks.items()) if track.waters],
                "am_work_sites": sorted(self.closed_am)}


def leg_ticks(track, percent, fast):
    return ceil(track.distance * 200 / ((30 if fast else 20) * percent))
