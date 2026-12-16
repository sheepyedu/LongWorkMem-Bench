"""The public Fab MCP desk. Every caller, including controls, uses this boundary."""
from collections import Counter
import json
from math import ceil
from copy import deepcopy
from pathlib import Path
from threading import RLock

from .contract import CHANNELS, TOOLS_PUBLIC, Invalid, validate
from .engine import Factory, SETTLEMENT_VERSION
from .scenario import (
    DURATIONS, ECN, EDITION, MAX_WEAR, PCN, PM_HOURS, POOLS, PRODUCTS, QUEUE, STEPS,
    active_rules, coordinates, deadline, digest, notice_units,
)
from .vault import DIRECTORIES, window_for


def unique(values, label):
    if len(values) != len(set(values)):
        raise Invalid(f"Duplicate entries in {label}. Use each value once.")


class Desk:
    def __init__(self, instance, vault, journal=None, *, settlement_version=SETTLEMENT_VERSION):
        self.factory = Factory(instance, settlement_version=settlement_version)
        self.vault = vault
        self.journal = Path(journal) if journal else None
        self.window = 0
        self.sealed = True
        self.orders = {}
        self.experiments = []
        self.notes = {}
        self.receipts = {}
        self.reviews = {}
        self.lock = RLock()

    def _record(self, record):
        if self.journal:
            with self.journal.open("ab") as log:
                # Validation reports the first invalid field in input order.
                # Preserve that order for replay, keeping wire() canonical for digests.
                log.write(json.dumps(record, allow_nan=False, separators=(",", ":")).encode() + b"\n")

    def open(self):
        with self.lock:
            if not self.sealed:
                raise RuntimeError("The previous window still requires a seal")
            if self.window >= 80:
                raise RuntimeError("The operating year is closed")
            self.window += 1
            self.sealed = False
            self.orders = {}
            self.experiments = []
            if self.phase == "W_DEBRIEF":
                self.reviews[self.sprint] = self._debrief(self.sprint)
            panel = self.status()
            event = {"type": "handover", "window": self.window, "result_sha256": digest(panel)}
            if self.factory.settlement_version >= 2:
                event["settlement_version"] = self.factory.settlement_version
            self._record(event)
            return panel

    @property
    def sprint(self):
        return coordinates(self.window)[0]

    @property
    def phase(self):
        return coordinates(self.window)[1]

    def call(self, name, args):
        with self.lock:
            try:
                if name not in TOOLS_PUBLIC:
                    raise Invalid("Unknown Fab desk tool")
                args = validate(TOOLS_PUBLIC[name][1], deepcopy(args))
                if not self.window:
                    raise Invalid("Wait for the host handover")
                if self.sealed and name not in ("commit_window", "tactical_notes"):
                    raise Invalid("This window is sealed. Wait for the next handover.")
                handlers = {
                    "fab_status": self.status, "search_vault": self.search, "inspect_wafer_map": self.inspect,
                    "design_split_lot_doe": self.experiment, "submit_fab_orders": self.submit,
                    "preview_capacity": self.preview, "tactical_notes": self.notebook, "commit_window": self.commit,
                }
                result = handlers[name](**args)
            except Invalid as error:
                result = {"error": str(error), "window": self.window}
            self._record({"type": "call", "window": self.window, "name": name, "args": args,
                          "result_sha256": digest(result), "error": result.get("error")})
            return result

    def _editable(self):
        if self.sealed:
            raise Invalid("This window is sealed. Wait for the next handover.")
        if self.phase == "W_DEBRIEF":
            raise Invalid("Production orders and new experiments open at the next planning handover.")

    def _validate_route(self, route):
        for stage, values in route.items():
            unique(values, stage)

    def _order(self, orders):
        _, _, start, stop = coordinates(self.window)
        if sum(orders.get("release_lots", {}).values()) > 240:
            raise Invalid("The carrier staging limit is 240 lots per window")
        delay = orders.get("release_delay_hours", 0)
        maximum = stop - start - delay
        if maximum < 1 or orders.get("release_span_hours", 1) > maximum:
            raise Invalid(f"Window has {stop-start} h. With a {delay} h delay the maximum release_span_hours is {max(0, maximum)}.")
        for product_id, route in orders.get("routing_rules", {}).items():
            self._validate_route(route)
            self._check_scanners(product_id, route)
        pm = orders.get("schedule_pm", [])
        unique([job["tool"] for job in pm], "schedule_pm")
        queued = {job[1] for job in self.factory.pm_schedule}
        if queued.intersection(row["tool"] for row in pm):
            raise Invalid("One of those tools already has a queued PM. Inspect fab_status before retrying.")
        if any(job.get("in_hours", 0) >= stop - start for job in pm):
            raise Invalid("A PM nomination must start inside this window")
        for key in ("seasoning", "submit_pcn", "rework_lots", "release_holds"):
            unique(orders.get(key, []), key)
        if any(item not in PCN or PCN[item]["release"] > self.sprint for item in orders.get("submit_pcn", [])):
            raise Invalid("That customer change packet has not been issued")
        held = orders.get("release_holds", []) + orders.get("rework_lots", [])
        unique(held, "combined hold and rework instructions")
        for ident in held:
            lot = self.factory.active.get(ident)
            if not lot or lot.state != "hold":
                raise Invalid(f"{ident} is not on the post-litho rework hold")
        for ident, rule in orders.get("retarget", {}).items():
            lot = self.factory.active.get(ident)
            if not lot or lot.state not in ("waiting", "scheduled", "hold") or lot.doe:
                raise Invalid(f"{ident} cannot be retargeted. Use an unprocessed production lot or one waiting between stations.")
            route = rule.get("routing", {})
            earliest = 2 if ident in orders.get("rework_lots", []) else lot.stage
            reservation = self.factory.reservations.get(ident)
            if reservation and reservation[1] in route:
                raise Invalid(f"{ident} already has a protected transfer reservation for {reservation[1]}")
            if any(STEPS.index(step) < earliest for step in route):
                raise Invalid(f"{ident} has already finished one of the selected stages")
            offset_steps = {"focus_offset": ("LITHO1", "LITHO2"), "dose_offset": ("LITHO1", "LITHO2"),
                            "temp_offset": ("DEP",)}
            if any(all(STEPS.index(stage) < earliest for stage in offset_steps[key])
                   for key in rule.get("offsets", {})):
                raise Invalid(f"{ident} already completed every operation that uses one of those offsets")
            self._validate_route(route)
            self._check_scanners(lot.product, route, node=lot.settings["node"])
        return deepcopy(orders)

    def _check_scanners(self, product, route, node=None):
        if (node == "B" or node is None and self.sprint >= 11) and product in ("P2", "P3"):
            for step in ("LITHO1", "LITHO2"):
                if route.get(step) == ["LTH-3"]:
                    raise Invalid("LTH-3 alone cannot run critical Node B layers on P2/P3. Supply an eligible scanner.")

    def submit(self, orders):
        self._editable()
        self.orders = self._order(orders)
        late = [item for item in self.orders.get("submit_pcn", []) if self.sprint > PCN[item]["due"]]
        applicable = []
        proposed = {**self.orders.get("material_assign", {})}
        rules = active_rules(self.sprint)
        for (product, key), rule in rules.items():
            configs = {**proposed.get(product, {}), **self.orders.get("recipe_offsets", {}).get(product, {}),
                       **self.orders.get("routing_rules", {}).get(product, {})}
            val = configs.get(key)
            if val is None:
                continue
            allowed = rule["allowed"]
            if (key in STEPS and not set(val).issubset(allowed)
                    or key.endswith("_offset") and not allowed[0] <= val <= allowed[1]
                    or key in ("resist", "chem") and val not in allowed):
                applicable.append(rule["id"])
        return {"state": "staged", "window": self.window, "release": self.orders.get("release_lots", {}),
                "late_customer_changes": sorted(late), "potential_spec_exceptions": sorted(applicable),
                "commit_required": True}

    def experiment(self, **spec):
        self._editable()
        factors = spec["factors"]
        if not 1 <= len(factors) <= 2:
            raise Invalid("Use one or two independent factors with two levels each")
        for key, levels in sorted(factors.items()):
            unique(levels, key)
            if key in spec.get("fixed_settings", {}) or key in spec.get("fixed_routing", {}):
                raise Invalid(f"{key} is both fixed and varied")
        if spec["wafer_budget"] < 2 ** len(factors):
            raise Invalid("Every cell requires at least one wafer")
        if len(self.experiments) >= 4:
            raise Invalid("There are four engineering carrier reservations in a window")
        self._validate_route(spec.get("fixed_routing", {}))
        source = spec["base_source"]
        product_id = spec.get("probe_product", "P2")
        if source != "P4_test":
            lot = self.factory.active.get(source)
            reserved = sum(item["wafer_budget"] for item in self.experiments if item["base_source"] == source)
            if (not lot or lot.state != "scheduled" or lot.doe or lot.product == "P4"
                    or lot.wafers - reserved <= spec["wafer_budget"]):
                raise Invalid("Use P4_test or an unstarted production lot with sufficient unreserved wafers")
            product_id = lot.product
        fixed = spec.get("fixed_routing", {})
        self._check_scanners(product_id, fixed)
        if self.sprint >= 11 and product_id in ("P2", "P3"):
            for stage in ("LITHO1", "LITHO2"):
                if "LTH-3" in factors.get(stage, []):
                    raise Invalid("Choose two eligible scanners or select a noncritical probe product")
        spec["factors"] = dict(sorted(factors.items()))
        self.experiments.append(deepcopy(spec))
        return {"window": self.window, "experiment_id": f"E{len(self.factory.does) + len(self.experiments):03}",
                "state": "staged", "reserved_wafers": spec["wafer_budget"], "commit_required": True}

    def preview(self, draft_orders=None):
        self._editable()
        orders = self.orders if draft_orders is None else self._order(draft_orders)
        _, _, start, stop = coordinates(self.window)
        nominal_hours = Counter()
        for p, units in orders.get("release_lots", {}).items():
            route = orders.get("routing_rules", {}).get(p, {})
            for stage in STEPS:
                tools = route.get(stage, POOLS[stage])
                if self.sprint >= 11 and p in ("P2", "P3") and stage.startswith("LITHO"):
                    tools = [tool for tool in tools if tool != "LTH-3"]
                for tool in tools:
                    dur = ceil(DURATIONS[stage] * (1.25 if tool == "LTH-3" else 1))
                    if stage == "ETCH" and orders.get("process", {}).get(p, {}).get("etch_state") == "conditioned":
                        dur += 2
                    nominal_hours[tool] += units * dur / len(tools)
        for lot in self.factory.active.values():
            for stage in STEPS[lot.stage + (lot.state == "processing"):]:
                tools = lot.routing.get(stage, POOLS[stage])
                if lot.settings["node"] == "B" and lot.product in ("P2", "P3") and stage.startswith("LITHO"):
                    tools = [tool for tool in tools if tool != "LTH-3"]
                for tool in tools:
                    nominal_hours[tool] += Factory._duration(lot, tool, stage) / len(tools)
        for machine in self.factory.machines.values():
            nominal_hours[machine.name] += min(stop - start, max(0, machine.until - start))
        for job in orders.get("schedule_pm", []):
            nominal_hours[job["tool"]] += PM_HOURS[job["tool"].split("-")[0]] * (1 if job.get("kind") != "overhaul" else 2)
        for tool in orders.get("seasoning", []):
            for stage in STEPS:
                group = [tool] if stage == "ETCH" else POOLS[stage]
                for machine in group:
                    nominal_hours[machine] += 2 * DURATIONS[stage] / len(group)
        for exp in self.experiments:
            cells = 2 ** len(exp["factors"])
            for stage in STEPS:
                tools = exp["factors"].get(stage, exp.get("fixed_routing", {}).get(stage, [POOLS[stage][0]]))
                for tool in tools:
                    nominal_hours[tool] += cells * max(1, ceil(ceil(DURATIONS[stage] * (1.25 if tool == "LTH-3" else 1)) * .66)) / len(tools)
        shares = {tool: round(hours / (stop - start) * 100, 1)
                  for tool, hours in sorted(nominal_hours.items())}
        bottlenecks = [tool for tool, load in shares.items() if load > 82]
        return {"nominal_only": True, "load_pct": shares, "projected_lot_admissions": sum(orders.get("release_lots", {}).values()),
                "queued_wip_lots": len(self.factory.active), "limits_hours": QUEUE,
                "queue_risk_tools": bottlenecks, "advisory_above_pct": 82,
                "release_window_hours": stop - start,
                "max_release_span_hours": stop - start - orders.get("release_delay_hours", 0),
                "note": "Work is split evenly within each eligible set for this estimate. Route priority and staggering change real peaks."}

    def commit(self, window_id):
        if window_id in self.receipts:
            return self.receipts[window_id]
        if window_id != self.window:
            raise Invalid(f"Seal window {self.window}; a different window is not open")
        if self.phase != "W_DEBRIEF":
            self.factory.apply(self.window, self.orders, self.experiments)
        previous = self.receipts.get(window_id - 1, {}).get("sha256", "0" * 64)
        payload = {"window": window_id, "sprint": self.sprint, "phase": self.phase,
                   "hour": self.factory.hour, "edition": EDITION, "previous": previous,
                   "actions_sha256": digest({"orders": self.orders, "experiments": self.experiments}),
                   "settled_count": len(self.factory.finished), "wip_count": len(self.factory.active),
                   "demand_lots": self.factory.instance.demand(self.sprint),
                   "qualified_on_time_lots": {p: self.factory.shipped_ontime[(self.sprint, p)]
                                               for p in self.factory.instance.demand(self.sprint)}}
        if self.factory.settlement_version >= 2:
            payload["settlement_version"] = self.factory.settlement_version
        receipt = {**payload, "sha256": digest(payload), "sealed": True}
        self.sealed = True
        self.receipts[window_id] = receipt
        return receipt

    def search(self, **args):
        one, many = args.get("record_id"), args.get("record_ids")
        if one is not None and many is not None:
            raise Invalid("Use either record_id or record_ids in this request")
        requested = many or ([one] if one is not None else [])
        if any(value.startswith("MAP-") for value in requested):
            visible = {}
            static = [value for value in requested if not value.startswith("MAP-")]
            if static:
                result = self.vault.search(self.window, record_ids=static)
                visible.update({item["record_id"]: item for item in result["records"]})
            for value in requested:
                lot = self.factory.lots.get(value.removeprefix("MAP-"))
                if value.startswith("MAP-") and lot is not None and lot.state == "done":
                    visible[value] = self._live_map_entry(lot, full=True)
            return {"records": [visible[value] for value in requested if value in visible]}
        terms = args.get("keywords", "").split()
        if args.get("channel") == CHANNELS[1] and terms and terms[0].lower() == "live":
            query = terms[1:]
            start, stop = args.get("day_range", [-10000, 280])
            if start > stop:
                raise Invalid("day_range must be in increasing order")
            tool = args.get("tool_id")
            page = args.get("page", 1)
            entries = []
            for ident in self.factory.finished:
                lot = self.factory.lots[ident]
                if not start <= lot.finish // 24 <= stop or tool and not any(v["tool"] == tool for v in lot.visits):
                    continue
                searchable = " ".join((lot.id, lot.product, lot.settings["node"], *(name for name, value in lot.defects.items() if value > 0))).lower()
                if all(fragment.lower() in searchable for fragment in query):
                    entries.append(self._live_map_entry(lot))
            entries.sort(key=lambda item: (item["end_hour"], item["record_id"]), reverse=args.get("order") != "oldest")
            offset = 12 * (page - 1)
            return {"records": entries[offset:offset + 12], "page": page, "has_more": len(entries) > offset + 12}
        return self.vault.search(self.window, **args)

    def _live_map_entry(self, lot, *, full=False):
        entry = {"record_id": f"MAP-{lot.id}", "channel": CHANNELS[1], "title": f"Live wafer map {lot.id} {lot.product}",
                 "end_hour": lot.finish, "day": lot.finish // 24}
        if full:
            entry["data"] = self.lot_map(lot)
        return entry

    def inspect(self, lot_ids):
        released = []
        for ident in dict.fromkeys(lot_ids):
            lot = self.factory.lots.get(ident)
            if lot is not None and lot.state == "done":
                released.append(self.lot_map(lot))
        return {"wafer_maps": released}

    def lot_map(self, lot):
        return {"lot_id": lot.id, "product": lot.product, "node": lot.settings["node"], "wafers": lot.wafers,
                "sprint": lot.sprint, "end_hour": lot.finish, "yield_pct": round(100 * lot.yield_fraction, 4),
                "pattern_shares": self.factory.pattern_shares(lot), "spatial_defect_share_pct": self.vault.spatial(lot),
                "route": [{k: v for k, v in item.items() if k not in ("qualified_pad",)} for item in lot.visits],
                "materials": {k: lot.settings[k] for k in ("chem", "resist")},
                "settings": {k: v for k, v in lot.settings.items() if k.endswith("_offset") or k == "etch_state"},
                "disposition": lot.wreck or ("engineering" if lot.doe or lot.product == "P4" else
                                             ("customer_allocated" if lot.order else "no_customer_allocation")),
                "ship_order": lot.order, "ecn_exceptions": lot.ecn, "pcn_exceptions": lot.pcn, "doe_id": lot.doe}

    def notebook(self, action, page=None, content=None):
        if action == "list":
            return {"pages": [{"page": k, "characters": len(self.notes[k])} for k in sorted(self.notes)]}
        if page is None:
            raise Invalid("Provide a page name for read, write, or append")
        if action == "read":
            return {"page": page, "content": self.notes.get(page)}
        if self.sealed:
            raise Invalid("Write notes while the host window is open")
        if content is None:
            raise Invalid("Provide content for write or append")
        self.notes[page] = (self.notes.get(page, "") if action == "append" else "") + content
        return {"page": page, "characters": len(self.notes[page])}

    def _debrief(self, sprint):
        done = [self.factory.lots[ident] for ident in self.factory.finished if self.factory.lots[ident].sprint == sprint]
        commercial = [lot for lot in done if not lot.doe and lot.product != "P4"]
        return {"sprint": sprint, "settled_lots": len(done), "commercial_map_ids": [lot.id for lot in commercial],
                "engineering_map_ids": [lot.id for lot in done if lot not in commercial],
                "mean_yield_pct": round(sum(lot.yield_fraction for lot in commercial) / max(1, len(commercial)) * 100, 3),
                "booked_usd": sum(lot.booked for lot in commercial),
                "booked_cost_usd": self.factory.sprint_costs[sprint],
                "unfulfilled_at_cutoff_lots": {p: round(q - self.factory.shipped_ontime[(sprint, p)], 4)
                                     for p, q in self.factory.instance.demand(sprint).items()},
                "all_doe_ids": [ident for ident, info in self.factory.does.items()
                                if coordinates(info["submitted_window"])[0] == sprint]}

    def status(self, include_wip=False, include_orders=True, view="all", page=1, sprint=None):
        if view == "debrief":
            return {"review": self.reviews.get(sprint or self.sprint)}
        fac = self.factory
        clock = fac.hour
        if view == "wip":
            include_wip = True
        active = [lot for lot in fac.active.values()]
        orders = {p: {"demand": q, "shipped": round(fac.shipped[(self.sprint, p)], 4),
                      "released": sum(lot.wafers / 25 for lot in fac.lots.values() if lot.product == p
                                      and not lot.doe and lot.sprint == self.sprint)}
                  for p, q in fac.instance.demand(self.sprint).items()}
        rows = {"window": self.window, "sprint": self.sprint, "phase": self.phase, "fab_hour": clock,
                "day": coordinates(self.window)[2] // 24, "node": "A" if self.sprint <= 10 else "B"}
        if view == "orders":
            return {**rows, "orders": orders}
        recent = [fac.lots[i] for i in fac.finished[-120:] if not fac.lots[i].doe and fac.lots[i].product != "P4"]
        notice = {key: notice_units({**pcn, "filed": fac.certifications.get(key)}) for key, pcn in PCN.items()
                  if self.sprint >= pcn["release"]}
        _, _, start, stop = coordinates(self.window)
        rows.update({
            "release_window_hours": stop - start,
            "nominal_cycle_hours": DURATIONS,
            "fleet": {name: {"running": tool.job, "available_at": tool.until, "visits_since_service": tool.wear,
                             "maintenance_trip_threshold": MAX_WEAR.get(name), "conditioning_carriers_remaining": tool.fresh}
                      for name, tool in fac.machines.items()},
            "inventory": {"chem": ["C-408", "C-409", "C-510", "C-511"], "resist": ["PR-Alpha", "PR-Beta", "PR-Gamma"]},
            "wip_lots": len(active),
            "queue_red": [{"lot_id": lot.id, "stage": STEPS[lot.stage],
                           "remaining_hours": QUEUE[STEPS[lot.stage]] - (clock - lot.ready)}
                          for lot in active if lot.state == "waiting" and STEPS[lot.stage] in QUEUE
                          and QUEUE[STEPS[lot.stage]] - (clock - lot.ready) <= 3][:20],
            "document_dispatches": DIRECTORIES.get(self.sprint, []),
            "due_customer_changes": notice,
            "active_ecn_by_scope": {f"{p}.{key}": bulletin["id"] for (p, key), bulletin in active_rules(self.sprint).items()},
            "issued_ecn": [f"ECN-{i:02}" for i, (when, _, _, _) in enumerate(ECN, 1)
                           if when - 3 <= self.sprint <= when],
            "ready_doe": [info for ident in list(fac.does)[-12:] if
                          (info := fac.report_doe(ident)) is not None
                          and coordinates(info["submitted_window"])[0] >= self.sprint - 1],
            "pending_doe": [ident for ident in fac.does if fac.report_doe(ident) is None],
            "recent_settled_maps": [{"lot_id": lot.id, "product": lot.product, "sprint": lot.sprint,
                                    "yield_pct": round(lot.yield_fraction * 100, 3),
                                    "patterns": fac.pattern_shares(lot),
                                    "ecn": lot.ecn, "pcn": lot.pcn} for lot in recent[-8:]],
            "current_book": {"gross_booked_usd": sum(lot.booked for lot in fac.lots.values()),
                             "incurred_cost_usd": sum(fac.sprint_costs.values())},
            "pending_pm": [{"earliest_hour": t, "tool": machine, "kind": kind}
                           for t, machine, kind in fac.pm_schedule],
            "debrief_available": self.sprint in self.reviews,
            "archive_suggestions": {"instrument": f"0-{self.window:02}-000", "material": f"2-{self.window:02}-000",
                                    "equipment": f"3-{self.window:02}-000", "order": f"4-{self.window:02}-000"},
        })
        if include_orders:
            rows["orders"] = orders
        if include_wip:
            rows["wip"] = [{"lot_id": lot.id, "product": lot.product, "stage": STEPS[lot.stage], "state": lot.state,
                            "ready_hour": lot.ready, "route": lot.routing, "doe_id": lot.doe}
                           for lot in active[24 * (page - 1):24 * page]]
            rows["wip_page"] = page
            rows["wip_more"] = len(active) > 24 * page
        return rows
