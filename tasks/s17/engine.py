"""Campaign chronology and public snapshots over the persistent simulator."""

from dataclasses import asdict

from .network import Network, OrderError
from .rail import Rail, total_people
from .scenario import EDITION, HORIZON, MINUTE, OPERATING, PHASES, WEEKS, WINDOWS, digest, wire


class Campaign:
    def __init__(self, scenario):
        self.scenario = scenario
        self.network = Network(scenario)
        self.rail = Rail(scenario)
        self.active, self.notes = {}, {}
        self.closed = True
        self.window = self.week = 0
        self.phase = None
        self.seals = []

    def open(self):
        if not self.closed or self.window == WINDOWS:
            raise OrderError("The host can open only the next unsettled window.")
        self.window += 1
        week, index = divmod(self.window - 1, len(PHASES))
        self.week, self.phase = week + 1, PHASES[index]
        self.closed = False
        if self.phase == "PLAN":
            self.active = {s.id: s for s in self.scenario.stations.values() if s.opens <= self.week}
            self.network.begin_week(self.week)
        self.rail.connect(self.network, self.active)

    def state(self, *, full=False, district=None):
        net, rail = self.network, self.rail
        stations = []
        for name, s in sorted(self.active.items()):
            if district and s.district != district:
                continue
            queue = rail.queues[name]
            data = {**s.public(), "interchange": name in net.hubs,
                    "waiting_inside": total_people(queue.inside), "waiting_outside": total_people(queue.outside)}
            if full:
                data.update(gate=net.gates.get(name, "open"), overload_person_minutes=queue.overload / MINUTE,
                            gate_closed_minutes=max(0, queue.closed_until - rail.time) / MINUTE)
            stations.append(data)
        line_data = [{"id": name, "path": list(line.path), "loop": line.loop,
                      "dispatch": asdict(net.plans[name]) if name in net.plans else None}
                     for name, line in sorted(net.lines.items())]
        board = {"edition": EDITION, "window": self.window, "week": self.week, "phase": self.phase,
                 "campaign_windows": WINDOWS, "clock_minutes": rail.time / MINUTE,
                 "continuation": self.window < WINDOWS, "stations": stations, "lines": line_data,
                 "resources": net.status(),
                 "incident_count": rail.incidents,
                 "last_seal": self.seals[-1]["sha256"] if self.seals else None,
                 "upgrades_available": self.phase == "REVIEW" and self.week < WEEKS}
        if full:
            board["tracks"] = [{"a": a, "b": b, **asdict(track)} for (a, b), track in sorted(net.tracks.items())]
            patterns = {t: service for service in net.services() for t in service.trains}
            board["trains"] = {t: train.public(rail.time, patterns.get(t)) for t, train in sorted(rail.trains.items())}
        return board

    def edit_topology(self, args):
        if self.phase != "PLAN":
            raise OrderError("Track works are accepted during PLAN.")
        self.network = self.network.topology(args["actions"], self.active, self.week)
        return {"resources": self.network.status(), "line_ids": sorted(self.network.lines)}

    def dispatch_trains(self, args):
        if self.phase == "REVIEW":
            raise OrderError("Dispatch is available during PLAN, AM, PM and EVENT.")
        self.network = self.network.dispatch(args["orders"], self.active)
        return {"patterns": [asdict(pattern) for pattern in self.network.services()],
                "resources": self.network.status()}

    def preview_network(self, args):
        net = self.network
        if args.get("actions"):
            if self.phase != "PLAN":
                raise OrderError("Draft track works are available during PLAN.")
            net = net.topology(args["actions"], self.active, self.week)
        if args.get("orders"):
            if self.phase == "REVIEW":
                raise OrderError("Draft dispatch resumes in PLAN.")
            net = net.dispatch(args["orders"], self.active)
        phase = self.phase if self.phase in OPERATING else "AM"
        reply = net.preview(self.week, phase)
        if origins := args.get("access_from"):
            if any(origin not in self.active for origin in origins):
                raise OrderError("Choose open stations for access_from.")
            reply["passenger_access"] = self.rail.preview_access(net, self.active, self.week, phase, origins)
        reply["draft"] = {"construction_tenths": net.construction - self.network.construction,
                          "crossing_permits": self.network.permits - net.permits,
                          "retired_tenths": net.retired - self.network.retired}
        return reply

    def weekly_telemetry(self, args):
        week, phase = args.get("week", self.week), args.get("phase")
        rows = [report for report in self.rail.per_slice if report["week"] == week
                and (phase is None or report["phase"] == phase)]
        return {"week": week, "operating_windows": rows} if rows else {"status": "not_found"}

    def commit_window(self, args):
        if args["window"] != self.window:
            raise OrderError("The window number must match the open board.")
        upgrade = args.get("upgrade")
        if self.phase == "REVIEW" and self.week < WEEKS:
            if upgrade is None:
                raise OrderError("Choose one weekly upgrade before sealing this review.")
            self.network.upgrade(upgrade)
        elif upgrade:
            raise OrderError("Weekly upgrades are awarded in the first fifteen REVIEW windows.")
        report = None
        if self.phase in OPERATING:
            condition = self.scenario.condition(self.week, self.phase)
            report = self.rail.operate(self.network, self.active, self.week, self.phase, condition, HORIZON)
        previous = self.seals[-1]["sha256"] if self.seals else None
        body = {"window": self.window, "week": self.week, "phase": self.phase, "previous_sha256": previous,
                "campaign_complete": self.window == WINDOWS, "operating_report": report, "upgrade": upgrade}
        checksum = digest(wire({**body, "state": self.state(full=True)}))
        seal = {**body, "sha256": checksum}
        self.seals.append(seal)
        self.closed = True
        return seal
