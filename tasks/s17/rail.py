"""Half-minute rail blocks, departures, and passenger conservation."""

from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field, replace
from functools import lru_cache
from heapq import heappop, heappush
from math import ceil

from .network import leg_ticks
from .scenario import (
    ABANDON_AFTER, ENTRY_LIMIT, HUB_LIMIT, INCIDENT_AT, MINUTE, SLOT,
    bend, crossed, crossing_sector, edge_key, pick, profiles, segments, weight_table,
)

WARMUP = 35 * MINUTE
NORMAL = {
    "AM": {"housing": 9, "business": 3, "education": 6, "civic": 5, "airport": 10, "venue": 3},
    "PM": {"housing": 4, "business": 9, "education": 6, "civic": 6, "airport": 10, "venue": 3},
    "EVENT": {"housing": 3, "business": 4, "education": 4, "civic": 4, "airport": 9, "venue": 15},
}
MARKET = {
    "AM": {"business": 48, "education": 27, "civic": 18, "airport": 16, "venue": 8, "housing": 12},
    "PM": {"housing": 52, "education": 20, "civic": 16, "airport": 16, "venue": 8, "business": 10},
    "EVENT": {"housing": 40, "business": 20, "education": 18, "civic": 17, "airport": 21, "venue": 18},
}


@dataclass
class Passenger:
    dest: str
    count: int
    born: int
    origin: str
    quarter: int
    flags: tuple
    transfers: int = 0
    available: int = 0
    exit_at: str = ""


@dataclass
class Train:
    location: str = "C02"
    moving_to: str | None = None
    eta: int = 0
    ready: int = 0
    direction: int = 1
    target_terminal: str | None = None
    signature: tuple | None = None
    board_processed: bool = False
    load: list = field(default_factory=list)

    def public(self, time, desired):
        return {"station": self.location, "next_station": self.moving_to,
                "minutes_until_arrival": max(0, self.eta - time) / MINUTE if self.moving_to else None,
                "assigned_pattern": desired.key if desired else None,
                "staging_for": self.target_terminal, "passengers": sum(p.count for p in self.load)}


@dataclass
class Queue:
    inside: list = field(default_factory=list)
    outside: deque = field(default_factory=deque)
    overload: int = 0
    closed_until: int = 0


@lru_cache(maxsize=1)
def empirical_flow():
    return {(r["role"], r["phase"], int(r["quarter"])):
            {k.removeprefix("observed_to_"): min(10, int(float(v) / 8))
             for k, v in r.items() if k.startswith("observed_to_")} for r in profiles()}


def total_people(iterable):
    return sum(p.count for p in iterable)


def allocate(total, weights):
    """Allocate integer cohort sizes with a stable largest-remainder rule."""
    denom = sum(weights)
    sizes = [total * w // denom for w in weights]
    order = sorted(range(len(weights)), key=lambda i: (-(total * weights[i] % denom), i))
    for i in order[:total - sum(sizes)]:
        sizes[i] += 1
    return sizes


class Rail:
    def __init__(self, scenario):
        self.scenario = scenario
        self.trains = {}
        self.queues = {}
        self.time = 0
        self.legacy_access = False
        self.block_free = {}
        self.junction_free = {}
        self.timetable_last = {}
        self.generated = 0
        self.completed = 0
        self.abandoned = 0
        self.total_ticks = 0
        self.limited_journey_ticks = 0
        self.transfers = 0
        self.limited_transfers = 0
        self.three_transfers = 0
        self.hubs_used = set()
        self.express_used = set()
        self.revenue_crossings = Counter()
        self.revenue_track = Counter()
        self.revenue_express = Counter()
        self.revenue_hubs = Counter()
        self.crossings_used = set()
        self.events = []
        self.flags_generated = Counter()
        self.flags_delivered = Counter()
        self.flags_timely = Counter()
        self.per_slice = []
        self.staging_overload = Counter()
        self.staging_outside = Counter()
        self.incidents = 0
        self.desired = {}
        self.network = None

    def connect(self, network, active):
        self.network, self.active = network, active
        for p in active:
            self.queues.setdefault(p, Queue())
        for t in network.fleet:
            self.trains.setdefault(t, Train())

    def _step_sign(self, service, node, sign):
        index = service.path.index(node)
        ahead = index + sign
        if service.loop:
            candidate = service.path[ahead % len(service.path)]
        elif 0 <= ahead < len(service.path):
            candidate = service.path[ahead]
        else:
            return None
        return candidate if self.factors.get(edge_key(node, candidate), 0) else None

    def _service_graph(self, services):
        graph = defaultdict(list)
        lines = defaultdict(set)
        for s in services:
            for stop in s.stops:
                lines[stop].add(s.line)
            dist = sum(leg_ticks(self.network.tracks[edge_key(a, b)], self.factors[edge_key(a, b)], s.fast)
                       for a, b in segments(s.path, s.loop) if self.factors[edge_key(a, b)])
            round_trip = max(4, (dist + len(s.stops)) * (1 if s.loop else 2))
            wait = min(36, max(2, ceil(round_trip / (len(s.trains) * 2))))
            directions = ((-1,) if s.bias == "reverse" else (1,)) if s.loop else (1, -1)
            for source in s.stops:
                for direction in directions:
                    cost, current = wait + 10, source
                    previous = None
                    for _ in range(len(s.path) - 1):
                        successor = self._step_sign(s, current, direction)
                        if successor is None:
                            break
                        pair = edge_key(current, successor)
                        if previous and not s.fast and bend(self.active[previous], self.active[current], self.active[successor]):
                            cost += 3
                        cost += leg_ticks(self.network.tracks[pair], self.factors[pair], s.fast)
                        if successor in s.stops:
                            graph[successor].append((source, cost, (s.key, successor, direction)))
                            cost += 1
                        previous, current = current, successor
        return graph, lines

    def _routes_to(self, dest):
        if dest not in self.routes:
            routes, costs = {}, {dest: 0}
            queue = [(0, dest)]
            while queue:
                cost, node = heappop(queue)
                if cost != costs[node]:
                    continue
                for origin, leg_cost, ride in self.graph[node]:
                    value = cost + leg_cost
                    if origin not in costs or value < costs[origin]:
                        costs[origin], routes[origin] = value, ride
                        heappush(queue, (value, origin))
                    elif value == costs[origin] and ride < routes[origin]:
                        routes[origin] = ride
            self.routes[dest] = routes
        return self.routes[dest]

    def _road_to(self, start, targets):
        key = start, tuple(targets)
        if key in self.roads:
            return self.roads[key]
        queue = [(0, start, ())]
        visited = set()
        while queue:
            cost, node, route = heappop(queue)
            if node in visited:
                continue
            visited.add(node)
            if node in targets:
                self.roads[key] = route
                return route
            for neighbor, weight in self.physical[node]:
                if neighbor not in visited:
                    heappush(queue, (cost + weight, neighbor, (*route, neighbor)))
        self.roads[key] = ()
        return ()

    def _prep(self, network, active, week, phase):
        self.connect(network, active)
        self.factors = network.timetable(week, phase)
        self.services = {s.key: s for s in network.services()}
        self.desired = {t: s for s in self.services.values() for t in s.trains}
        self.graph, self.lines_at = self._service_graph(self.services.values())
        self.routes, self.roads = {}, {}
        self.physical = defaultdict(list)
        for (a, b), factor in sorted(self.factors.items()):
            if factor:
                t = leg_ticks(network.tracks[a, b], factor, False)
                self.physical[a].append((b, t))
                self.physical[b].append((a, t))

    def _staffed_stops(self, trains):
        """Find the live parts of each service after its empty yard moves."""
        reached = defaultdict(set)
        for name, service in self.desired.items():
            # Never unload a real passenger or advance the actual train during a draft.
            train = replace(trains.get(name, Train()), load=[])
            train.location = train.moving_to or train.location
            self._adopt(name, train, service)
            start = train.location
            target = train.target_terminal
            if target and target != start and self._road_to(start, (target,)):
                start = target
            elif start not in service.path:
                route = self._road_to(start, service.path)
                if not route:
                    continue
                start = route[-1]
            seen = reached[service.key]
            pending = [start]
            while pending:
                current = pending.pop()
                if current in seen:
                    continue
                seen.add(current)
                for direction in (1, -1):
                    neighbor = self._step_sign(service, current, direction)
                    if neighbor is not None:
                        pending.append(neighbor)
        return reached

    def preview_access(self, network, active, week, phase, origins):
        preview = Rail(self.scenario)
        preview._prep(network, active, week, phase)
        if not self.legacy_access:
            staffed = preview._staffed_stops(self.trains)
            for dest, legs in preview.graph.items():
                preview.graph[dest] = [leg for leg in legs if leg[0] in staffed[leg[2][0]]]
        destinations = {origin: [] for origin in origins}
        for stop in sorted(active):
            routes = preview._routes_to(stop)
            for origin, reached in destinations.items():
                if origin in routes:
                    reached.append(stop)
        unreachable = []
        for name, service in sorted(preview.desired.items()):
            train = self.trains.get(name)
            start = (train.moving_to or train.location) if train else "C02"
            if start not in service.path and not preview._road_to(start, service.path):
                unreachable.append({"train": name, "station": start, "pattern": service.key})
        return {"destinations": destinations, "trains_without_track_access": unreachable}

    def _demand(self, week, phase, condition, start):
        schedule = defaultdict(list)
        ids = sorted(self.active)
        weights = weight_table()
        affected = bool(condition["restrictions"]) or condition["wet_percent"] != 100
        restricted = {(item["water"], item["sector"]) for item in condition["restrictions"]}
        for ordinal, a in enumerate(ids):
            source = self.active[a]
            candidates = [b for b in ids if b != a]
            if not candidates:
                continue
            base = NORMAL[phase][source.kind]
            if week >= 9 and phase in ("AM", "PM"):
                if (phase == "AM" and source.kind == "housing") or (phase == "PM" and source.kind == "business"):
                    base += 4
                if phase == "AM" and source.district == "S":
                    base += 2
            for quarter in range(8):
                actual = empirical_flow()[source.kind, phase, quarter]
                grid = []
                for b in candidates:
                    dest = self.active[b]
                    distance = abs(dest.x - source.x) + abs(dest.y - source.y)
                    w = (MARKET[phase][dest.kind] + actual[dest.kind]) * 24 // (12 + distance)
                    if set(source.corridors) & set(dest.corridors):
                        w += 22
                    if dest.kind == "airport" and week in (7, 8, 9):
                        w += 7
                    grid.append((b, max(1, w + pick(self.scenario.seed, f"od/{a}/{b}/{phase}", 5))))
                selected = sorted(grid, key=lambda k: (-k[1], k[0]))[:5]
                n = max(1, (base * weights[source.kind, phase][quarter] * condition["wet_percent"] + 5000) // 10000)
                if source.kind == "airport" and week in (7, 8, 9):
                    n += 3
                pulse = condition["pulse"]
                pulse_active = bool(pulse and a == pulse["station"] and
                                    pulse["start_minute"] <= quarter * 15 < pulse["start_minute"] + pulse["length_minutes"])
                if pulse_active:
                    n *= pulse["multiplier"]
                for i, ((dest, _), count) in enumerate(zip(selected, allocate(n, [w for _, w in selected]), strict=True)):
                    if not count:
                        continue
                    tags = []
                    for mark in (a, dest):
                        if week < self.active[mark].opens + 3:
                            tags.append("opening/" + mark)
                    if week in (7, 8, 9) and (a == "E02" or dest == "E02"):
                        tags.append("airport")
                    if pulse_active:
                        tags.append("arena")
                    if affected:
                        tags.append("disruption")
                        target = self.active[dest]
                        if condition["wet_percent"] != 100 or any(
                            (water, crossing_sector(source, target)) in restricted for water in crossed(source, target)
                        ):
                            tags.append("disruption_exposed")
                    if week >= 11:
                        tags.append("late")
                    # Cohorts use one of five evenly spaced arrival bands inside each quarter.
                    birth = start + quarter * SLOT + 2 + ((ordinal + i) % 5) * 6
                    schedule[birth].append(Passenger(dest, count, birth, a, quarter, tuple(tags), available=birth))
        return schedule

    def _move(self, label, train, target, *, fast=False):
        pair = edge_key(train.location, target)
        factor = self.factors.get(pair, 0)
        block = train.location, target
        if not factor or self.block_free.get(block, 0) > self.time:
            return
        due = self.time + leg_ticks(self.network.tracks[pair], factor, fast)
        train.moving_to, train.eta = target, due
        self.block_free[block] = due
        if train.signature and train.target_terminal is None:
            self.segment_seats[block] += 60 * (train.signature[2] + 1)
            count = total_people(train.load)
            self.segment_load[block] += count
            if count:
                self.revenue_track[pair, self.network.tracks[pair].opened] += count
            if count and self.network.tracks[pair].waters:
                self.crossings_used.add(pair)
                self.revenue_crossings[pair] += count
            if count and fast:
                self.express_used.add(label)
                self.revenue_express[label] += count

    def _set_direction(self, service, train):
        node = train.location
        if not self._step_sign(service, node, train.direction) and self._step_sign(service, node, -train.direction):
            train.direction *= -1

    def _transfer(self, stop, passenger):
        self.queues[stop].inside.append(replace(passenger, transfers=passenger.transfers + 1,
                                                available=self.time + 4, exit_at=""))

    def _finish(self, p):
        self.completed += p.count
        duration = self.time - p.born
        self.total_ticks += duration * p.count
        self.limited_journey_ticks += min(duration, ABANDON_AFTER) * p.count
        self.transfers += p.transfers * p.count
        self.limited_transfers += min(p.transfers, 3) * p.count
        self.three_transfers += p.count if p.transfers >= 3 else 0
        for flag in p.flags:
            self.flags_delivered[flag] += p.count
            if duration <= (42 if flag == "arena" else 65) * MINUTE:
                self.flags_timely[flag] += p.count

    def _adopt(self, label, train, service):
        signature = (service.key, service.path, service.cars, service.stops, service.bias) if service else None
        if signature == train.signature:
            return
        for p in train.load:
            if p.dest == train.location:
                self._finish(p)
            else:
                self._transfer(train.location, p)
        train.load.clear()
        train.signature = signature
        train.target_terminal = None
        train.board_processed = False
        if service:
            rank = service.trains.index(label)
            if service.loop:
                target = service.path[rank * len(service.path) // len(service.trains)]
                train.direction = -1 if service.bias == "reverse" else 1
            else:
                reverse = service.bias == "reverse" or (service.bias == "even" and rank % 2 == 1)
                target = service.path[-1 if reverse else 0]
                train.direction = -1 if reverse else 1
            train.target_terminal = target
            train.ready = max(train.ready, self.time + service.cars + rank // 2 * 4)

    def _visit(self, label, train, service):
        stop = train.location
        if train.board_processed:
            return
        if stop not in service.stops:
            train.board_processed = True
            return
        junction = len(self.lines_at[stop]) >= (5 if stop in self.network.hubs else 3)
        if junction and self.junction_free.get(stop, 0) > self.time:
            return
        exit_count = 0
        survivors = []
        for p in train.load:
            if p.exit_at != stop:
                survivors.append(p)
                continue
            exit_count += p.count
            if p.dest == stop:
                self._finish(p)
            else:
                self._transfer(stop, p)
        train.load = survivors
        room = 60 * (1 + service.cars) - total_people(train.load)
        boarded = 0
        remaining = []
        bank = self.queues[stop]
        for p in bank.inside:
            if room and p.available <= self.time:
                ride = self._routes_to(p.dest).get(stop)
                if ride and ride[0] == service.key and ride[2] == train.direction:
                    take = min(room, p.count)
                    room -= take
                    boarded += take
                    train.load.append(replace(p, count=take, exit_at=ride[1]))
                    p.count -= take
            if p.count:
                remaining.append(p)
        bank.inside = remaining
        if stop in self.network.hubs and boarded + exit_count:
            self.hubs_used.add(stop)
            self.revenue_hubs[stop] += boarded + exit_count
        dwell = max(1, ceil((boarded + exit_count) * MINUTE / (75 if stop in self.network.hubs else 30)))
        dwell = ceil(dwell * (100 + 6 * service.cars) / 100)
        if junction:
            dwell = ceil(dwell * 1.6) + 2
            self.junction_free[stop] = self.time + dwell
            self.junction_load += boarded + exit_count
        train.ready = self.time + dwell
        train.board_processed = True

    def _vehicle_tick(self, label, train):
        arrived_from = None
        if train.moving_to:
            if self.time < train.eta:
                return
            arrived_from = train.location
            train.location, train.moving_to = train.moving_to, None
            train.board_processed = False
        service = self.desired.get(label)
        self._adopt(label, train, service)
        if service is None or self.time < train.ready:
            return
        if train.target_terminal is not None or train.location not in service.path:
            if train.target_terminal != train.location:
                route = self._road_to(train.location, (train.target_terminal,)) if train.target_terminal else ()
                if not route and train.location not in service.path:
                    route = self._road_to(train.location, service.path)
                if route:
                    # Empty yard moves use the conventional shunting profile.
                    if arrived_from and bend(self.active[arrived_from], self.active[train.location], self.active[route[0]]):
                        train.ready = self.time + 3
                        return
                    self._move(label, train, route[0])
                    return
                if train.location not in service.path:
                    return
            train.target_terminal = None
        self._set_direction(service, train)
        successor = self._step_sign(service, train.location, train.direction)
        if successor is None:
            if train.load:
                for p in train.load:
                    if p.dest == train.location:
                        self._finish(p)
                    else:
                        self._transfer(train.location, p)
                train.load.clear()
            return
        if arrived_from and arrived_from != successor and train.location in self.active and not service.fast:
            if bend(self.active[arrived_from], self.active[train.location], self.active[successor]):
                self.bend_ticks += 3 * total_people(train.load)
                train.ready = self.time + 3
                return
        if not train.board_processed:
            self._visit(label, train, service)
        if train.board_processed and self.time >= train.ready:
            self._move(label, train, successor, fast=service.fast)

    def _gates(self, cut, week, phase):
        for station, q in self.queues.items():
            inside = []
            for p in q.inside:
                if self.time - p.born <= ABANDON_AFTER:
                    inside.append(p)
                else:
                    self.abandoned += p.count
            q.inside = inside
            while q.outside and self.time - q.outside[0].born > ABANDON_AFTER:
                self.abandoned += q.outside.popleft().count
            capacity = HUB_LIMIT if station in self.network.hubs else ENTRY_LIMIT
            load = total_people(q.inside)
            if q.closed_until <= self.time:
                maximum = max(0, capacity - load) if self.network.gates.get(station) == "meter" else 10**9
                while q.outside and maximum:
                    p = q.outside[0]
                    admitted = min(maximum, p.count)
                    q.inside.append(replace(p, count=admitted))
                    maximum -= admitted
                    load += admitted
                    p.count -= admitted
                    if not p.count:
                        q.outside.popleft()
            excess = max(0, load - capacity)
            q.overload = q.overload + excess if excess else max(0, q.overload - 25)
            if cut:
                self.peak[station] = max(self.peak[station], load)
                self.peak_outside[station] = max(self.peak_outside[station], total_people(q.outside))
                self.people_over += excess
                self.outside_wait += total_people(q.outside)
            else:
                self.staging_overload[week, phase] += excess
                self.staging_outside[week, phase] += total_people(q.outside)
            if excess and q.overload >= INCIDENT_AT * MINUTE and q.closed_until <= self.time:
                triggered_at = q.overload
                q.closed_until = self.time + 15 * MINUTE
                q.overload = INCIDENT_AT * MINUTE // 2
                self.incidents += 1
                self.events.append({"week": week, "phase": phase, "station": station, "tick": self.time,
                                    "overload_half_person_minutes": triggered_at, "platform": load,
                                    "reopens_tick": q.closed_until})

    def operate(self, network, active, week, phase, condition, duration):
        self._prep(network, active, week, phase)
        start = self.time + WARMUP
        schedule = self._demand(week, phase, condition, start)
        initial = self.generated, self.completed, self.abandoned, self.total_ticks, self.transfers, self.incidents
        self.segment_load, self.segment_seats = Counter(), Counter()
        self.peak, self.peak_outside = defaultdict(int), defaultdict(int)
        self.people_over, self.outside_wait, self.junction_load, self.bend_ticks = 0, 0, 0, 0
        for tick in range(self.time + 1, start + duration + 1):
            self.time = tick
            for p in schedule.get(tick, ()):
                self.generated += p.count
                for flag in p.flags:
                    self.flags_generated[flag] += p.count
                self.queues[p.origin].outside.append(p)
            self._gates(tick > start, week, phase)
            for name, t in self.trains.items():
                self._vehicle_tick(name, t)
        closed = sum(total_people(q.inside) + total_people(q.outside) for q in self.queues.values())
        running = sum(total_people(t.load) for t in self.trains.values())
        conservation = self.completed + self.abandoned + closed + running
        if conservation != self.generated:
            raise RuntimeError(f"Passenger ledger does not conserve entrants: {conservation} != {self.generated}")
        after = self.generated, self.completed, self.abandoned, self.total_ticks, self.transfers, self.incidents
        stats = dict(zip(("generated", "completed", "abandoned", "journey_ticks", "transfers", "incidents"),
                         (b - a for a, b in zip(initial, after)), strict=True))
        top = sorted(self.segment_load, key=lambda e: (-self.segment_load[e] * 100 // self.segment_seats[e], e))
        report = {"week": week, "phase": phase, **stats,
                  "mean_journey_minutes": stats["journey_ticks"] / (stats["completed"] * MINUTE)
                  if stats["completed"] else None,
                  "mean_transfers": stats["transfers"] / stats["completed"] if stats["completed"] else None,
                  "pending_platforms_and_gates": closed,
                  "on_board": running, "peak_platform": dict(self.peak), "peak_outside": dict(self.peak_outside),
                  "overload_half_person_minutes": self.people_over, "outside_half_person_minutes": self.outside_wait,
                  "junction_movements": self.junction_load, "bend_passenger_half_minutes": self.bend_ticks,
                  "loaded_segments": [{"from": a, "to": b, "riders": self.segment_load[a, b],
                                       "seats": self.segment_seats[a, b]} for a, b in top[:12]],
                  "faults": self.events[-stats["incidents"]:] if stats["incidents"] else []}
        self.per_slice.append(report)
        return report
