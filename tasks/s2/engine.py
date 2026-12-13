"""Host-only hour-granular, persistent-flow factory and physical settlement."""
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from itertools import product
import math

from .physics import outcome
from .scenario import (
    BUFFER, DURATIONS, IE_COST, MAX_WEAR, PCN, PM_HOURS, POOLS, PRODUCTS, QUEUE, STEPS,
    TOOLS, active_rules, coordinates, deadline, supplier,
)


@dataclass
class Machine:
    name: str
    job: str | None = None
    until: int = 0
    wear: int = 0
    fresh: int = 0
    pad_until: int = -1
    pad_installed_at: int = -1


@dataclass
class Lot:
    id: str
    product: str
    wafers: int
    sprint: int
    released: int
    routing: dict
    settings: dict
    certifications: tuple
    doe: str | None = None
    cell: tuple = ()
    stage: int = 0
    ready: int = 0
    state: str = "scheduled"
    costs: int = 0
    visits: list = field(default_factory=list)
    reworks: int = 0
    finish: int | None = None
    yield_fraction: float | None = None
    defects: dict = field(default_factory=dict)
    causes: dict = field(default_factory=dict)
    ecn: list = field(default_factory=list)
    pcn: list = field(default_factory=list)
    order: str | None = None
    booked: float = 0
    wreck: str | None = None


SETTLEMENT_VERSION = 2


class Factory:
    """A deterministic event schedule on an integer-hour clock."""

    def __init__(self, instance, *, nominal=False, settlement_version=SETTLEMENT_VERSION):
        if type(settlement_version) is not int or settlement_version not in (1, SETTLEMENT_VERSION):
            raise ValueError("Unknown settlement version")
        self.settlement_version = settlement_version
        self.instance = instance
        self.bindings = instance.bindings
        self.nominal = nominal
        self.hour = 0
        self.lots = {}
        self.active = {}
        self.finished = []
        self.machines = {tool: Machine(tool) for tool in TOOLS}
        self.certifications = {}
        self.does = {}
        self.pm = []
        self.pm_schedule = []
        self.failures = []
        self.deadlocks = []
        self.bad_season = []
        self.dispatch = "balanced"
        self.shipped = defaultdict(float)
        self.shipped_ontime = defaultdict(float)
        self.sprint_costs = Counter()
        self.rework_cost = 0
        self.last_progress = 0
        self.reservations = {}

    def add_lot(self, product_id, wafers, sprint, start, routing, settings, doe=None, cell=(), cost=None):
        ident = f"L{len(self.lots) + 1:05}"
        if cost is None:
            cost = PRODUCTS[product_id][2]
        cfg = {"chem": "C-408", "resist": "PR-Alpha", "node": "A" if sprint <= 10 else "B", **settings}
        lot = Lot(ident, product_id, wafers, sprint, start, dict(routing), cfg,
                  tuple(sorted(self.certifications)), doe, cell, ready=start, costs=cost)
        self.lots[ident] = self.active[ident] = lot
        self.sprint_costs[sprint] += cost
        if len(self.active) > 240 and doe is None and not settings.get("seasoning"):
            lot.wreck = "carrier_staging_overflow"
            self._settle(lot, self.hour)
        return lot

    def apply(self, window, orders, experiments):
        sprint, phase, start, stop = coordinates(window)
        self.dispatch = orders.get("dispatch", self.dispatch)
        for key in orders.get("submit_pcn", []):
            notice = PCN[key]
            if sprint <= notice["due"]:
                self.certifications.setdefault(key, sprint)
        for job in orders.get("schedule_pm", []):
            self.pm_schedule.append((start + job.get("in_hours", 0), job["tool"], job.get("kind", "routine")))
        for lot_id in orders.get("release_holds", []):
            lot = self.active[lot_id]
            lot.state = "waiting"
        for lot_id in orders.get("rework_lots", []):
            lot = self.active[lot_id]
            lot.state = "waiting"
            lot.reworks += 1
            lot.stage = 2
            lot.ready = start
            lot.settings["focus_offset"] = 0
            lot.settings["dose_offset"] = 0
            self.sprint_costs[sprint] += 8400
            self.rework_cost += 8400
        for lot_id, rule in orders.get("retarget", {}).items():
            lot = self.active[lot_id]
            lot.routing.update(rule.get("routing", {}))
            lot.settings.update(rule.get("offsets", {}))
        # Two 25-wafer engineering lots, each consuming actual route slots.
        for tool in orders.get("seasoning", []):
            for offset in (0, 1):
                scheduled = [t for t, name, _ in self.pm_schedule if name == tool]
                after = max(scheduled, default=start)
                self.add_lot("P4", 25, sprint, after + offset, {"ETCH": [tool]},
                             {"seasoning": True, "hold_after_litho": False})
        limits = orders.get("release_lots", {})
        order_list = [p for index in range(max(limits.values(), default=0))
                      for p in PRODUCTS if index < limits.get(p, 0)]
        delay = orders.get("release_delay_hours", 0)
        span = orders.get("release_span_hours", max(1, stop - start - delay - 32))
        for index, product_id in enumerate(order_list):
            route = orders.get("routing_rules", {}).get(product_id, {})
            cfg = {**orders.get("material_assign", {}).get(product_id, {}),
                   **orders.get("recipe_offsets", {}).get(product_id, {}),
                   **orders.get("process", {}).get(product_id, {})}
            self.add_lot(product_id, 25, sprint, start + delay + (index * span) // len(order_list), route, cfg)
        for experiment in experiments:
            self._add_experiment(experiment, sprint, start, window)
        self._advance(stop)

    def _add_experiment(self, spec, sprint, start, window):
        tag = f"E{len(self.does) + 1:03}"
        factors = spec["factors"]
        levels = list(product(*factors.values()))
        budget = spec["wafer_budget"]
        inherited = {}
        route = {step: [choices[0]] for step, choices in POOLS.items()}
        sample = spec.get("probe_product", "P2")
        parent = spec["base_source"]
        if parent != "P4_test":
            source = self.active[parent]
            source.wafers -= budget
            sample = source.product
            inherited = dict(source.settings)
            route.update(source.routing)
        # Reference settings freeze across arms when the samples are queued.
        cfg = {**inherited, **spec.get("fixed_settings", {}), "hold_after_litho": False, "seasoning": False}
        route.update(spec.get("fixed_routing", {}))
        arms = []
        for i, cell in enumerate(levels):
            wafers = budget // len(levels) + int(i < budget % len(levels))
            routing = {**route, **{k: [v] for k, v in zip(factors, cell) if k in POOLS}}
            settings = {**cfg, **{k: v for k, v in zip(factors, cell) if k not in POOLS}}
            lot = self.add_lot(sample, wafers, sprint, start + 7 * i, routing, settings, tag, cell, cost=wafers * IE_COST)
            arms.append(lot.id)
        self.does[tag] = {"id": tag, "submitted_window": window, "factors": factors, "arm_ids": arms,
                          "wafer_budget": budget, "base_source": parent}

    def _advance(self, stop):
        for tick in range(self.hour, stop):
            self._tick(tick)
        self.hour = stop

    def _tick(self, tick):
        self._finish_visits(tick)
        self._start_pm(tick)
        candidates = [lot for lot in self.active.values() if lot.state in ("scheduled", "waiting") and lot.ready <= tick]
        candidates.sort(key=lambda lot: (not self._reserved_now(lot, tick), self._priority(lot)))
        occupancy = Counter(lot.stage + (lot.state == "processing") for lot in self.active.values()
                            if lot.state in ("waiting", "processing"))
        for lot in candidates:
            current = lot.stage
            stage = STEPS[current]
            if self._buffer_unavailable(current + 1, occupancy, lot.id):
                continue
            choices = self._eligible(lot, stage)
            reservation = self.reservations.get(lot.id)
            if reservation is not None:
                machine_name, planned_stage, planned_start, _ = reservation
                if planned_stage == stage:
                    if planned_start > tick:
                        continue
                    choices = (machine_name,)
            for name in choices:
                machine = self.machines[name]
                if machine.job is not None or machine.until > tick:
                    continue
                duration = self._duration(lot, name, stage)
                if not self._slot_clear(name, tick, duration, lot.id):
                    continue
                guarded = self.dispatch == "reentry_first" or lot.doe
                if guarded and stage == "ETCH" and machine.fresh and not lot.doe and not lot.settings.get("seasoning"):
                    continue
                following = {"TRACK": "LITHO1", "ETCH": "DEP"}.get(stage)
                if guarded and following and not self._reserve(lot, following, tick + duration, occupancy):
                    continue
                if machine.job is None:
                    already_waiting = lot.state == "waiting"
                    if reservation and reservation[1] == stage:
                        del self.reservations[lot.id]
                    self._start_visit(lot, machine, stage, tick)
                    if already_waiting:
                        occupancy[current] -= 1
                    if lot.state == "processing":
                        occupancy[current + 1] += 1
                    break
        if (candidates and tick - self.last_progress >= 30
                and (not self.deadlocks or tick - self.deadlocks[-1] >= 30)):
            self.deadlocks.append(tick)

    def _eligible(self, lot, stage):
        tools = lot.routing.get(stage, POOLS[stage])
        if stage.startswith("LITHO") and lot.settings["node"] == "B" and lot.product in ("P2", "P3"):
            return [name for name in tools if name != "LTH-3"]
        return tools

    def _slot_clear(self, tool, tick, duration, lot_id):
        return not any(name == tool and key != lot_id and tick < slot_end and tick + duration > slot_start
                       for key, (name, _, slot_start, slot_end) in self.reservations.items())

    def _reserved_now(self, lot, tick):
        r = self.reservations.get(lot.id)
        return r is not None and r[1] == STEPS[lot.stage] and r[2] <= tick

    def _buffer_unavailable(self, downstream, occupancy, own):
        if downstream >= len(STEPS) or STEPS[downstream] not in BUFFER:
            return False
        reserved = sum(key != own and STEPS.index(slot[1]) + 1 == downstream
                       for key, slot in self.reservations.items())
        return occupancy[downstream] + reserved >= BUFFER[STEPS[downstream]]

    def _reserve(self, lot, stage, ready, occupancy):
        if self._buffer_unavailable(STEPS.index(stage) + 1, occupancy, lot.id):
            return False
        options = []
        for index, name in enumerate(self._eligible(lot, stage)):
            machine = self.machines[name]
            duration = self._duration(lot, name, stage)
            for tick in range(max(ready, machine.until), ready + QUEUE[stage] + 1):
                if self._slot_clear(name, tick, duration, lot.id):
                    options.append((tick, index, name, duration))
                    break
        if not options:
            return False
        tick, _, name, duration = min(options)
        self.reservations[lot.id] = (name, stage, tick, tick + duration)
        return True

    @staticmethod
    def _duration(lot, name, stage):
        duration = DURATIONS[stage]
        if name == "LTH-3":
            duration = math.ceil(duration * 1.25)
        if lot.doe:
            duration = max(1, math.ceil(duration * .66))
        if stage == "ETCH" and lot.settings.get("etch_state") == "conditioned":
            duration += 2
        return duration

    def _priority(self, lot):
        stage = STEPS[lot.stage]
        sequence = -lot.stage if self.dispatch != "first_pass_first" else lot.stage
        if self.dispatch == "balanced" and stage not in QUEUE:
            sequence = 0
        if lot.settings.get("seasoning") and stage == "ETCH":
            rank = 0
        elif lot.doe:
            rank = 1
        elif self.dispatch == "reentry_first" and stage == "LITHO2":
            rank = 2
        else:
            rank = 3
        return rank, sequence, lot.ready, lot.id

    def _start_pm(self, tick):
        awaiting = []
        for time, name, kind in self.pm_schedule:
            machine = self.machines[name]
            if time > tick or machine.job is not None or machine.until > tick:
                awaiting.append((time, name, kind))
                continue
            family = name.split("-")[0]
            before = machine.wear
            machine.until = tick + PM_HOURS[family] * (2 if kind == "overhaul" else 1)
            machine.wear = 0
            if family == "ETC":
                machine.fresh = 2
            else:
                machine.pad_until = tick + 336
                machine.pad_installed_at = tick
            self.pm.append({"hour": tick, "tool": name, "kind": kind, "wear_before": before, "until": machine.until})
            self.sprint_costs[tick // 336 + 1] += (85_000 if kind == "overhaul" else 23_000)
        self.pm_schedule = awaiting

    def _start_visit(self, lot, machine, stage, tick):
        name = machine.name
        if not self.nominal and name in MAX_WEAR and machine.wear >= MAX_WEAR[name]:
            self.failures.append({"hour": tick, "tool": name, "lot": lot.id})
            machine.wear = 0
            machine.fresh = 2 if stage == "ETCH" else 0
            machine.until = tick + 36
            lot.wreck = "unplanned_down"
            self.sprint_costs[tick // 336 + 1] += 145_000
            self._settle(lot, tick)
            return
        duration = self._duration(lot, name, stage)
        wait = tick - lot.ready
        fresh = stage == "ETCH" and machine.fresh > 0
        if fresh:
            if lot.settings.get("seasoning"):
                machine.fresh -= 1
            elif lot.product != "P4" and not lot.doe:
                machine.fresh -= 1
                self.bad_season.append({"hour": tick, "tool": name, "lot": lot.id})
        settings = {key: lot.settings.get(key, 0) for key in
                    {"LITHO1": ("focus_offset", "dose_offset"), "LITHO2": ("focus_offset", "dose_offset"),
                     "DEP": ("temp_offset",), "ETCH": ("etch_state",)}.get(stage, ())}
        lot.visits.append({"settings": settings, "stage": stage, "tool": name, "start": tick, "end": tick + duration,
                           "wait": wait, "q_excess": max(0, wait - QUEUE.get(stage, wait)),
                           "wear": machine.wear, "fresh": fresh, "qualified_pad": machine.pad_until > tick and machine.pad_installed_at >= 5376})
        machine.wear += 1
        machine.job, machine.until = lot.id, tick + duration
        lot.state = "processing"
        self.last_progress = tick

    def _finish_visits(self, tick):
        for machine in self.machines.values():
            if not machine.job or machine.until > tick:
                continue
            lot = self.active[machine.job]
            machine.job = None
            lot.stage += 1
            lot.ready = tick
            if lot.stage == len(STEPS):
                self._settle(lot, tick)
            elif lot.stage == 3 and lot.settings.get("hold_after_litho") and lot.reworks == 0:
                lot.state = "hold"
            else:
                lot.state = "waiting"
            self.last_progress = tick

    def _settle(self, lot, tick):
        lot.state, lot.finish = "done", tick
        settings = dict(lot.settings)
        # LITHO1 and LITHO2 are separate exposures. Only repeated passes of
        # LITHO1 supersede one another. Compliance still checks every visit.
        seen_first = False
        for visit in reversed(lot.visits):
            if visit["stage"] == "LITHO1" and self.settlement_version >= 2:
                if seen_first:
                    continue
                seen_first = True
            settings.update(visit["settings"])
        lot.yield_fraction, lot.defects, lot.causes = outcome(
            lot.sprint, self.bindings, settings, lot.visits, PRODUCTS[lot.product][0], nominal=self.nominal,
        )
        if lot.wreck:
            lot.yield_fraction = 0.0
        if lot.product != "P4" and not lot.doe:
            self._check_release(lot)
            if not lot.ecn and not lot.pcn and lot.yield_fraction >= PRODUCTS[lot.product][3]:
                self._ship(lot)
            else:
                self.sprint_costs[tick // 336 + 1] += 14_000
        self.reservations.pop(lot.id, None)
        self.finished.append(lot.id)
        del self.active[lot.id]

    @staticmethod
    def _order_exceptions(lot, sprint):
        ecn, pcn = [], []
        for (product_id, field), row in active_rules(sprint).items():
            if product_id != lot.product:
                continue
            allowed = row["allowed"]
            if field in STEPS:
                ok = all(v["tool"] in allowed for v in lot.visits if v["stage"] == field)
            elif field.endswith("_offset"):
                ok = all(allowed[0] <= v["settings"][field] <= allowed[1]
                         for v in lot.visits if field in v["settings"])
            else:
                ok = lot.settings.get(field) in allowed
            if not ok:
                ecn.append(row["id"])
        if lot.product == "P3":
            for key, notice in PCN.items():
                value = lot.settings["node"] if notice["field"] == "node" else supplier(lot.settings["chem"])
                effective = sprint >= notice["effective"]
                expected = notice["qualified"] if effective else notice["previous"]
                if value != expected or (effective and key not in lot.certifications):
                    pcn.append(key)
        return ecn, pcn

    def _check_release(self, lot):
        lot.ecn, lot.pcn = self._order_exceptions(lot, lot.sprint)

    def _ship(self, lot):
        quantity = lot.wafers / 25
        eligible = min(20, max(lot.sprint, (lot.finish or 0) // 336 + 1))
        order = (eligible, *range(1, eligible))
        for sprint in order:
            if sprint != lot.sprint and any(self._order_exceptions(lot, sprint)):
                continue
            key = sprint, lot.product
            outstanding = self.instance.demand(sprint)[lot.product] - self.shipped[key]
            # Do not pledge partial customer lots to different deliveries.
            if outstanding + 1e-9 < quantity:
                continue
            self.shipped[key] += quantity
            lot.order = f"O{sprint:02}-{lot.product}"
            is_on_time = lot.finish is not None and lot.finish < deadline(sprint)
            if is_on_time:
                self.shipped_ontime[key] += quantity
            lot.booked = round(quantity * PRODUCTS[lot.product][1] * lot.yield_fraction)
            return
        # Surplus wafers can be stored, but draw no revenue in this twelve-month book.

    def report_doe(self, ident, *, early=True):
        design = self.does[ident]
        arms = [self.lots[lot_id] for lot_id in design["arm_ids"]]
        if any(lot.state != "done" for lot in arms):
            return None
        if not early and any(lot.finish >= self.hour for lot in arms):
            return None
        cells = [{"lot_id": lot.id, "levels": dict(zip(design["factors"], lot.cell)), "wafers": lot.wafers,
                  "yield_pct": round(lot.yield_fraction * 100, 4),
                  "patterns": self.pattern_shares(lot), "routes": [r["tool"] for r in lot.visits]}
                 for lot in arms]
        effects = {}
        for factor_index, factor_name in enumerate(design["factors"]):
            raw_levels = list(design["factors"][factor_name])
            means = [sum(c["yield_pct"] for c, lot in zip(cells, arms) if lot.cell[factor_index] == value)
                     / (len(cells) // 2) for value in raw_levels]
            effects[factor_name] = round(means[1] - means[0], 4)
        interaction = None
        if len(effects) == 2:
            a00, a01, a10, a11 = (c["yield_pct"] for c in cells)
            interaction = round(a11 - a10 - a01 + a00, 4)
        comparable = all(not lot.wreck and all(v["q_excess"] == 0 for v in lot.visits) for lot in arms)
        return {**design, "cells": cells, "main_effect_pp": effects, "interaction_pp": interaction,
                "no_excess_queue_or_crash": comparable}

    @staticmethod
    def pattern_shares(lot):
        total = sum(lot.defects.values())
        return {key: round(value / total, 4) for key, value in sorted(lot.defects.items()) if value > 0}

    def ledger(self):
        return {"hour": self.hour, "lots": [asdict(lot) for lot in self.lots.values()], "pm": self.pm,
                "open_queue_expirations": [lot.id for lot in self.active.values()
                                           if lot.state == "waiting" and STEPS[lot.stage] in QUEUE
                                           and self.hour - lot.ready > QUEUE[STEPS[lot.stage]]],
                "failures": self.failures, "deadlocks": self.deadlocks, "bad_season": self.bad_season,
                "doe": self.does, "pcn": self.certifications, "costs": dict(self.sprint_costs),
                "orders": [{"id": f"O{s:02}-{p}", "sprint": s, "product": p, "quantity": q,
                            "shipped": self.shipped.get((s, p), 0.0), "on_time": self.shipped_ontime.get((s, p), 0.0)}
                           for s in range(1, 21) for p, q in self.instance.demand(s).items()]}
