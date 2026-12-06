"""Integer-minute rescue simulation. This module stays in the referee."""

from collections import Counter
from dataclasses import dataclass

from .scenario import (
    AIR_TYPES, ARRIVAL, BANDS, BLOCK, COILS_MAX, EMITTERS, FINAL_MINUTE,
    FLIGHT_STOCK, LANE_Y, LANES, MILESTONES, PACE, SCREENS, SUPPLY_MAX, SURFACES,
    SERVICE_REACH, TENDER_PACKS, WATCHES, WATCH_MINUTES, WORK_OFFSET, digest, wire,
)


class OrderError(ValueError):
    pass


@dataclass
class Hull:
    hull: int = 100
    fuel: int = SUPPLY_MAX
    coils: int = 0
    docked: int | None = None


@dataclass
class Craft:
    kind: str
    endurance: int
    turnaround: int
    cost: int
    state: str = "ready"
    transition: int = 0
    remaining: int = 0


class Campaign:
    def __init__(self, scenario):
        self.scenario = scenario
        self.minute = 0
        self.watch = 0
        self.window = 0
        self.live_done = 0
        self.debriefs = 0
        self.phase = "start"
        self.closed = True
        self.x, self.y = 0, LANE_Y[1]
        self.route = 1
        self.pace = "hold"
        self.light = "dim"
        self.layer = "upper"
        self.hulls = {name: Hull(coils=COILS_MAX if name in EMITTERS else 0) for name in SURFACES}
        self.air = {
            f"{kind}-{i:02}": Craft(kind, endurance, cool, cost)
            for kind, (count, endurance, cool, cost) in AIR_TYPES.items()
            for i in range(1, count + 1)
        }
        self.packs = TENDER_PACKS
        self.flight = FLIGHT_STOCK
        self.transfer = 0
        self.transfer_hit = False
        self.weather = None
        self.surge = None
        self.work = None
        self.link = None
        self.annotation = None
        self.signals = []
        self.notes = {}
        self.events = []
        self.seals = []
        self.work_done = {name: 0 for name in self.scenario.by_name}
        self.tries = Counter()
        self.band_counts = [0] * len(BANDS)
        self.bloom = 0
        self.early_bright = 0
        self.supply_fail = False
        self.flight_fail = False
        self.covered_late = 0
        self.covered_harbor = 0
        self.late_water = 0
        self.late_lights = 0
        self.late_leaks = 0
        self.late_crests = 0
        self.safe_transfers = 0
        self.fuel_losses = 0
        self.coils_used = 0
        self.wasted = 0
        self.coordinated = 0
        self.milestones = {}

    def log(self, kind, **fields):
        self.events.append({"minute": self.minute, "window": self.window, "watch": self.watch,
                            "kind": kind, **fields})

    @property
    def lane(self):
        return min(range(3), key=lambda index: abs(LANE_Y[index] - self.y))

    @property
    def deck_closed(self):
        return self.weather["weather_lane"] == self.lane and self.hulls["Atlas"].docked is None

    @property
    def active_air(self):
        return Counter(unit.kind for unit in self.air.values() if unit.state == "on_station")

    @property
    def convoy_alive(self):
        return any(self.hulls[name].hull > 0 for name in ("Relief-A", "Relief-B"))

    def open(self):
        if not self.closed or self.debriefs == WATCHES // BLOCK:
            raise OrderError("No new window can open.")
        self.window += 1
        self.closed = False
        if self.live_done // BLOCK > self.debriefs:
            self.phase = "debrief"
            return
        self.phase = "live"
        self.watch = self.live_done + 1
        self.link = None
        self.annotation = None
        self.weather = self.scenario.weather(self.watch)
        self.surge = self.scenario.surge(self.watch)
        self.work = self.scenario.by_watch.get(self.watch)
        if self.work and self.work_done[self.work.name] == 100:
            self.work = None
        if self.watch == 49:
            self.bloom = self.scenario.pattern(self.band_counts)
            self.log("bloom_shift", observed_dial_delta=self.bloom)
        self.signals = []
        if self.surge:
            self.signals.append({"trace": self.surge["name"], "kind": "crest", "spotted": self.minute,
                                 "service_at": self.surge["at"]})
        if self.work:
            self.signals.append({"trace": self.work.name, "kind": self.work.kind, "spotted": self.minute,
                                 "service_at": self.live_done * WATCH_MINUTES + WORK_OFFSET,
                                 "chart_east": self.scenario.work_east(self.watch) / 1000})

    def state(self, *, full=False):
        if self.weather is None:
            raise OrderError("The watch has not opened.")
        state = {
            "window": self.window, "watch": self.watch, "phase": self.phase, "sealed": self.closed,
            "minute": self.minute, "boundary_minute": self.watch * WATCH_MINUTES,
            "operation": (self.watch - 1) // BLOCK + 1, "x": self.x / 1000, "y": self.y / 1000,
            "lane": LANES[self.lane], "course": LANES[self.route], "pace": self.pace,
            "light": self.light, "layer": self.layer, "deck_closed": self.deck_closed,
            "flight_stock": self.flight, "packs": self.packs, "transfer_minutes": self.transfer,
            "lowest_hull": min(unit.hull for unit in self.hulls.values()),
            "lowest_fuel": min((unit.fuel for unit in self.hulls.values() if unit.hull and unit.docked is None), default=0),
            "air": dict(self.active_air), "completed": {key: value for key, value in self.work_done.items() if value},
            "contacts": [signal for signal in self.signals if 0 <= self.minute - signal["spotted"] < 15],
            "registered": {"crest": self.link, "service": self.annotation},
            "open_service": (
                {"target": self.work.name, "settles_at": (self.watch - 1) * WATCH_MINUTES + WORK_OFFSET}
                if self.phase == "live" and not self.closed and self.work is not None
                and self.minute < (self.watch - 1) * WATCH_MINUTES + WORK_OFFSET else None
            ),
        }
        if full:
            state["fleet"] = {k: {"hull": v.hull, "fuel": v.fuel, "coils": v.coils,
                                  "docked_at": v.docked} for k, v in self.hulls.items()}
            state["aircraft"] = {
                k: {"kind": v.kind, "state": v.state, "minutes_available": v.remaining,
                    "phase_eta_minute": v.transition if v.state in {"launching", "returning", "refit"} else None}
                for k, v in self.air.items()
            }
        if self.phase == "debrief":
            period = (state["operation"] - 1) * BLOCK
            entries = [e for e in self.events if e["watch"] > period]
            state["debrief"] = {
                "operation": state["operation"], "outcome_counts": dict(Counter(e["kind"] for e in entries)),
                "outcomes": [e for e in entries if e["kind"] in
                             {"crest", "work", "transfer_finish", "transfer_abort", "arrival", "air_loss", "bloom_shift"}],
                "weather_comparisons": [
                    {"watch": w, "forecast_lane": LANES[self.scenario.forecast_lane(w)],
                     "observed_lane": LANES[self.scenario.storm_lane(w)]}
                    for w in range(period + 1, self.watch + 1) if self.scenario.storm_lane(w) is not None
                ],
            }
        return state

    def _live(self):
        if self.phase != "live":
            raise OrderError("This order needs an open live watch.")

    def fleet_orders(self, args):
        self._live()
        new_route = LANES.index(args["lane"]) if "lane" in args else self.route
        new_pace = args.get("pace", self.pace)
        transfer = args.get("transfer")
        if transfer == "begin":
            if self.transfer or self.packs == 0 or not self.hulls["Tender"].hull or not self.convoy_alive:
                raise OrderError("A tender pack or available receiving convoy is required.")
            if new_pace != "cruise" or self.y != LANE_Y[new_route] or self.deck_closed:
                raise OrderError("A transfer starts on a settled cruise lane outside the closed-deck band.")
        elif self.transfer and transfer != "abort" and (new_route != self.route or new_pace != "cruise"):
            raise OrderError("Abort the transfer before changing lane or pace.")
        if transfer == "abort" and not self.transfer:
            raise OrderError("No transfer is underway.")
        self.route, self.pace = new_route, new_pace
        self.light = args.get("light", self.light)
        self.layer = args.get("layer", self.layer)
        if transfer == "begin":
            self.transfer = 90
            self.transfer_hit = False
            self.log("transfer_start", packs=self.packs, lane=LANES[self.lane])
        if transfer == "abort":
            self._abort_transfer("order")
        self.log("fleet_order", order=dict(args))
        return {"accepted": dict(args), "course": LANES[self.route], "pace": self.pace,
                "minutes_left": self.transfer}

    def air_orders(self, args):
        self._live()
        launches, recalls = args.get("launch", []), args.get("recall", [])
        if not launches and not recalls:
            raise OrderError("Provide a launch or recall.")
        if set(launches).intersection(recalls):
            raise OrderError("An aircraft cannot launch and recall in one group.")
        if self.deck_closed and launches:
            raise OrderError("The moving front has closed the launch deck. Recalls may queue.")
        if not self.hulls["Atlas"].hull:
            raise OrderError("The flight deck is unavailable.")
        for name in launches:
            if name not in self.air or self.air[name].state != "ready":
                raise OrderError(f"{name} is not ready for launch.")
        for name in recalls:
            if name not in self.air or self.air[name].state != "on_station":
                raise OrderError(f"{name} is not on station.")
        cost = sum(self.air[name].cost for name in launches)
        if cost > self.flight:
            raise OrderError("The hub has insufficient flight stock for this group.")
        active_deck = sum(unit.state == "launching" for unit in self.air.values())
        if active_deck + len(launches) > 4:
            raise OrderError("The deck can queue at most four simultaneous launches.")
        self.flight -= cost
        for name in launches:
            craft = self.air[name]
            craft.state = "launching"
            craft.transition = self.minute + 15
            craft.remaining = craft.endurance
        for name in recalls:
            craft = self.air[name]
            craft.state = "returning"
            craft.transition = self.minute + 15
        self.log("air_order", launch=launches, recall=recalls, flight_cost=cost)
        return {"launch": launches, "recall": recalls, "scheduled_minute": self.minute + 15, "stock": self.flight}

    def lattice_orders(self, args):
        self._live()
        purpose = args["purpose"]
        if purpose == "guard":
            if set(args) != {"purpose", "target", "band", "emitters"}:
                raise OrderError("Guard needs target, band and emitters.")
            if self.surge is None or args["target"] != self.surge["name"] or self.minute >= self.surge["at"]:
                raise OrderError("That crest is not open for orders.")
            if any(not self.hulls[k].hull or self.hulls[k].coils < 1 for k in args["emitters"]):
                raise OrderError("Each emitter must be online with a charged coil.")
            self.link = dict(args)
        else:
            if set(args) != {"purpose", "target", "band", "lane"}:
                raise OrderError("Service needs target, band and lane.")
            if self.work is None or args["target"] != self.work.name or self.minute >= self.live_done * WATCH_MINUTES + WORK_OFFSET:
                raise OrderError("That opportunity is not open for orders.")
            self.annotation = dict(args)
        self.log("lattice_order", order=dict(args))
        return {"registered": dict(args), "settles_at": self.surge["at"] if purpose == "guard" else
                self.live_done * WATCH_MINUTES + WORK_OFFSET}

    def _abort_transfer(self, reason):
        self.log("transfer_abort", reason=reason, minutes_left=self.transfer)
        self.transfer = 0
        self.transfer_hit = False

    def _move(self):
        if not self.convoy_alive:
            return
        pace, demand = PACE[self.pace]
        demand += (30 * self.weather["swell"]) if pace else 0
        powering = [unit for unit in self.hulls.values() if unit.hull and unit.docked is None]
        for unit in powering:
            unit.fuel = max(0, unit.fuel - demand)
        if any(not unit.fuel for unit in powering):
            if not self.supply_fail:
                self.log("supply_depleted")
            self.supply_fail = True
            pace //= 2
        target = LANE_Y[self.route]
        self.y += max(-2500, min(2500, target - self.y))
        if pace:
            delta = max(0, pace - self.weather["drag"] - 4 * (self.y != target))
            self.x = min(ARRIVAL, self.x + delta)
        if self.x == ARRIVAL:
            for name, unit in self.hulls.items():
                if unit.hull and unit.docked is None:
                    unit.docked = self.minute
                    self.log("arrival", unit=name)

    def _air_tick(self):
        atlas = self.hulls["Atlas"]
        for name, craft in self.air.items():
            if craft.state in {"on_station", "returning"}:
                craft.remaining -= 1
                if craft.state == "returning" and self.minute >= craft.transition and atlas.hull and not self.deck_closed:
                    craft.state = "refit"
                    craft.transition = self.minute + craft.turnaround
                    craft.remaining = 0
                    self.log("recovered", aircraft=name)
                elif craft.remaining <= 0:
                    craft.state = "lost"
                    self.fuel_losses += 1
                    self.log("air_loss", aircraft=name, cause="reserve")
                elif craft.remaining == 45:
                    self.log("low_reserve", aircraft=name)
            elif craft.state == "launching":
                if not atlas.hull:
                    craft.state = "lost"
                    self.log("air_loss", aircraft=name, cause="deck")
                elif not self.deck_closed and self.minute >= craft.transition:
                    craft.state = "on_station"
                    self.log("on_station", aircraft=name)
            elif craft.state == "refit" and self.minute == craft.transition:
                craft.state = "ready"
                self.log("deck_ready", aircraft=name)
        if not atlas.hull:
            for name, craft in self.air.items():
                if craft.state in {"ready", "refit"}:
                    craft.state = "lost"
                    self.log("air_loss", aircraft=name, cause="deck")
        if not self.flight and atlas.hull and any(craft.state == "ready" for craft in self.air.values()):
            if not self.flight_fail:
                self.log("flight_store_depleted")
            self.flight_fail = True

    def _transfer_tick(self):
        if not self.transfer:
            return
        if not self.hulls["Tender"].hull or not self.convoy_alive or self.deck_closed:
            self._abort_transfer("tender unavailable or front on lane")
            return
        self.transfer -= 1
        if not self.transfer:
            self.packs -= 1
            self.flight = min(FLIGHT_STOCK + 12, self.flight + 37)
            for unit in self.hulls.values():
                if unit.hull:
                    unit.fuel = SUPPLY_MAX
                    if unit.coils or any(unit is self.hulls[name] for name in EMITTERS):
                        unit.coils = COILS_MAX
            self.safe_transfers += not self.transfer_hit
            self.log("transfer_finish", safe=not self.transfer_hit, packs=self.packs, flight=self.flight)

    def _crest(self, active):
        phase, loads = self.surge["phase"], self.surge["pulls"]
        lane = self.lane
        pressure = loads[lane] + 2 * (self.light == "bright") + 2 * (self.pace == "sprint")
        pressure += self.weather["weather_lane"] == lane
        pressure = max(0, pressure - 3 * (self.x == ARRIVAL))
        passive = 1 + int(self.pace in {"hold", "quiet"}) + int(active["Relay"] > 0)
        guard = self.link
        matching = guard is not None and BANDS[phase] == guard["band"]
        used = []
        if guard:
            for name in guard["emitters"]:
                unit = self.hulls[name]
                if unit.hull and unit.coils:
                    unit.coils -= 1
                    used.append(name)
        count = len(used)
        if matching:
            protection = (0, 4, 8)[count] if active["Relay"] else (0, 3, 6)[count]
            self.wasted += max(0, count - (2 if pressure > passive + (4 if active["Relay"] else 3) else
                                          int(pressure > passive)))

        else:
            protection = count
            self.wasted += count
        self.coils_used += count
        leak = max(0, pressure - passive - protection)
        if matching and count == 2 and passive + protection // 2 < pressure and not leak:
            self.coordinated += 1
        if self.watch > 48:
            self.late_crests += 1
            self.late_leaks += leak > 0
        damage = {}
        if leak:
            self.transfer_hit |= bool(self.transfer)
            for name, unit in self.hulls.items():
                if not unit.hull or unit.docked is not None:
                    continue
                multiplier = 4 if name.startswith("Relief") else 3 if name in {"Tender", "Atlas"} else 2
                before = unit.hull
                unit.hull = max(0, unit.hull - multiplier * leak)
                damage[name] = before - unit.hull
        self.log("crest", trace=self.surge["name"], lane=LANES[lane], pressure=pressure,
                 shield=passive + protection, leak=leak, band=BANDS[phase], emitters=used, damage=damage)
        self.link = None

    def _service(self, active):
        work, plan = self.work, self.annotation
        if not work:
            return
        rule_layer = "lower" if self.scenario.source_phase(self.watch) % 2 else "upper"
        lane, band = self.scenario.answer(work, self.watch, self.bloom)
        outcome = "unattended"
        applied = 0
        if plan:
            self.tries[work.name] += 1
            seen_lane, seen_band = LANES.index(plan["lane"]), BANDS.index(plan["band"])
            if self.watch <= 48:
                self.band_counts[seen_band] += 1
            visual_aid = self.light == "bright" and work.kind in {"beacon", "shadow"}
            lateral = abs(lane - self.lane) <= 1 or bool(active["Relay"]) or visual_aid
            east_reachable = abs(self.scenario.work_east(self.watch) - self.x) <= SERVICE_REACH
            in_reach = lateral and east_reachable
            outcome = "misaligned" if east_reachable else "out_of_chart_reach"
            if seen_lane == lane and seen_band == band and in_reach and self.convoy_alive:
                if work.kind == "drifter":
                    applied = 100 if active["Survey"] or (self.layer == rule_layer and self.hulls["Sounder"].hull) else 60
                elif work.kind == "knot":
                    online = sum(self.hulls[k].hull > 0 for k in SCREENS)
                    applied = 100 if active["Courier"] or online >= 2 else 60
                elif work.kind == "beacon":
                    applied = 100 if active["Tuner"] else 60 if active["Relay"] else 25
                else:
                    applied = 100 if active["Survey"] or active["Tuner"] else 60
                outcome = "restored" if applied == 100 else "stabilized"
            elif seen_lane == lane and in_reach and self.convoy_alive:
                applied = 25
                outcome = "located"
        self.work_done[work.name] = max(applied, self.work_done[work.name])
        self.log("work", trace=work.name, category=work.kind, outcome=outcome, integrity=self.work_done[work.name],
                 chart_east=self.scenario.work_east(self.watch) / 1000, convoy_east=self.x / 1000)
        self.annotation = None

    def _tick(self):
        self.minute += 1
        self._move()
        self._air_tick()
        active = self.active_air
        if self.surge and self.minute == self.surge["at"]:
            self._crest(active)
        self._transfer_tick()
        if self.work and self.minute == self.live_done * WATCH_MINUTES + WORK_OFFSET:
            self._service(active)
        if self.minute <= FINAL_MINUTE // 2 and self.light == "bright":
            self.early_bright += 1
        if self.minute > FINAL_MINUTE // 2:
            self.covered_late += active["Relay"] > 0
        if self.minute > FINAL_MINUTE - 360:
            approach = self.x >= 350_000 and self.convoy_alive
            self.covered_harbor += approach and active["Relay"] > 0
            self.late_water += approach and self.work_done["Mirror"] == 100
            self.late_lights += approach and min(self.work_done["Lantern-N"], self.work_done["Lantern-S"]) == 100

    def _seal(self):
        self.closed = True
        summary = {"window": self.window, "watch": self.watch, "phase": self.phase, "minute": self.minute,
                   "events": len(self.events), "prev": self.seals[-1]["sha256"] if self.seals else None}
        self.seals.append({**summary, "sha256": digest(wire({**summary, "state": self.state(full=True),
                                                           "log": self.events[self.seals[-1]["events"] if self.seals else 0:]}))})
        return self.seals[-1]

    def advance_time(self, args):
        if self.phase == "debrief":
            if args != {"confirm_debrief": True}:
                raise OrderError("Confirm this frozen debrief with confirm_debrief: true.")
            self.debriefs += 1
            return {"receipt": self._seal(), "finished": self.debriefs == WATCHES // BLOCK}
        if "minutes" not in args or args.get("confirm_debrief", False):
            raise OrderError("Supply minutes and optionally stop_on for a live watch.")
        events = len(self.events)
        boundary = self.watch * WATCH_MINUTES
        triggers = set(args.get("stop_on", []))
        at = min(boundary, self.minute + args["minutes"])
        stopped = []
        while self.minute < at:
            start = len(self.events)
            self._tick()
            stopped = list(dict.fromkeys(e["kind"] for e in self.events[start:] if e["kind"] in triggers))
            if stopped:
                break
        result = {"minute": self.minute, "boundary_minute": boundary, "triggers": stopped,
                  "events": self.events[events:]}
        if self.minute == boundary:
            self.live_done += 1
            if self.watch in MILESTONES:
                self.milestones[self.watch] = self.x
            result["receipt"] = self._seal()
        return result
