"""Calibration actors. Each policy consumes the same public packets and MCP calls."""

import argparse
from pathlib import Path

from .desk import Desk
from .scenario import BANDS, CALIBRATION_SEEDS, LANES, PUBLIC_SEED, WINDOWS, wire

POLICIES = ("Direct-Rush", "Always-Luminous", "Myopic-Screen-Only", "Static-Doctrine", "Reference-100")
OFFSETS = {"north": 132, "middle": 200, "south": 268}


class Policy:
    def __init__(self, name, old_dossiers=None, bloom=None, *, hold_outer=False):
        self.name = name
        self.hold_outer = hold_outer
        self.collected = {}
        self.old_dossiers = old_dossiers or {}
        self.old_bloom = bloom
        self.weather = {}
        self.forecasts = {}
        self.bloom = 0

    def read(self, records):
        for row in records:
            data = row["facts"]
            if data["role"] in {"signed_notch", "signed_pigment"}:
                self.collected.setdefault(data["name"], {}).update(
                    {key: value for key, value in data.items() if key not in {"role", "name"}}
                )

    def turn(self, packet, call):
        def use(name, **kwargs):
            result = call(name, kwargs)
            if result["status"] != "ok":
                raise ValueError(f"{self.name}, {state['window']}: {name} {kwargs!r} => {result}")
            return result

        state = packet["board"]
        if state["phase"] == "debrief":
            if self.name == POLICIES[-1]:
                use("tactical_notes", action="write", page="Signed route and bench fragments", content=wire(self.collected))
            use("advance_time", confirm_debrief=True)
            return

        watch = state["watch"]
        docs = packet["files"]
        self.read(docs)
        facts = {row["facts"]["role"]: row["facts"] for row in docs if row["ref"].startswith("Watch/")}
        wx = facts["weather"]
        self.weather[watch] = wx
        self.forecasts.update(facts["forecast"]["strip"])
        job = next((event for event in state["contacts"] if event["kind"] != "crest"), None)
        is_crest = "crest_load" in facts
        if self.name == POLICIES[0]:
            if watch == 1:
                use("fleet_orders", pace="sprint", lane="middle", light="bright")
            use("advance_time", minutes=60)
            return
        advanced = self.name in POLICIES[3:]
        reference = self.name == POLICIES[-1]
        fresh = use("tactical_picture", detail="full")
        fleet, air = fresh["fleet"], fresh["aircraft"]
        course = state["course"]
        if wx["weather_lane"] == state["lane"] and advanced and not state["transfer_minutes"]:
            suitable = [lane for lane in LANES if lane != wx["weather_lane"]]
            course = min(suitable, key=lambda lane: abs(OFFSETS[lane] - state["y"]))
        pace = "cruise"
        if self.name == POLICIES[1]:
            pace = "cruise"
        elif self.name == POLICIES[2] and not state["transfer_minutes"]:
            pace = "quiet" if watch > 23 and state["x"] > watch * 4.45 else "cruise"
        if self.hold_outer:
            pace = "hold"
        light = "bright" if self.name == POLICIES[1] else "dim"
        fleet_order = {}
        if course != state["course"]:
            fleet_order["lane"] = course
        if pace != state["pace"]:
            fleet_order["pace"] = pace
        if light != state["light"]:
            fleet_order["light"] = light
        start_transfer = (
            not self.hold_outer and (advanced or self.name == POLICIES[1]) and fresh["packs"] and not fresh["transfer_minutes"] and fleet["Tender"]["hull"] and
            (21 <= watch <= 23 or 50 <= watch <= 79) and
            (fresh["lowest_fuel"] < 1_510_000 if fresh["packs"] == 2 else
             fresh["lowest_fuel"] < 1_100_000 or fresh["flight_stock"] < 16) and
            wx["weather_lane"] is None and course == fresh["lane"] and state["lowest_hull"] > 0
        )
        if start_transfer:
            fleet_order["transfer"] = "begin"
        if fleet_order:
            use("fleet_orders", **fleet_order)
        # Clear an observed front before queueing launches. The watch stays open.
        elapsed = 0
        if state["deck_closed"] and advanced and course != state["lane"]:
            elapsed = int(abs(state["y"] - (OFFSETS[state["lane"]] + OFFSETS[course]) / 2) // 2.5) + 1
            use("advance_time", minutes=elapsed)
            fresh = use("tactical_picture", detail="full")
            air = fresh["aircraft"]

        if watch >= 49 and reference:
            sensor = use("sensor_telemetry", channel="echo")
            observed = (BANDS.index(sensor["measured_bloom_peak"]) - BANDS.index(sensor["bench_reference"])) % 4
            self.bloom = observed if self.old_bloom is None else self.old_bloom

        on_station = {name: unit for name, unit in air.items() if unit["state"] == "on_station"}
        recalls, launches = [], []
        flight_budget = fresh["flight_stock"]

        def launch(kind):
            nonlocal flight_budget
            nominal = {"Relay": 3, "Courier": 2, "Tuner": 3, "Survey": 2}[kind]
            candidate = next((name for name, item in air.items() if name not in launches and
                              item["kind"] == kind and item["state"] == "ready"), None)
            if candidate and flight_budget >= nominal and not fresh["deck_closed"] and fleet["Atlas"]["hull"]:
                launches.append(candidate)
                flight_budget -= nominal

        relay = [unit for unit in on_station.values() if unit["kind"] == "Relay"]
        in_launch = any(unit["kind"] == "Relay" and unit["state"] == "launching" for unit in air.values())
        if advanced or self.name == POLICIES[1]:
            if not in_launch and max((unit["minutes_available"] for unit in relay), default=0) <= 110:
                launch("Relay")
        elif self.name == POLICIES[2] and not relay and not in_launch and (is_crest or job):
            launch("Relay")
        for name, unit in on_station.items():
            if unit["kind"] == "Relay":
                if unit["minutes_available"] <= 56 or (
                    len(relay) > 1 and unit["minutes_available"] + 10 < max(r["minutes_available"] for r in relay)
                ):
                    recalls.append(name)
            elif unit["minutes_available"] <= 58 or job is None:
                recalls.append(name)

        needed = {"drifter": "Survey", "beacon": "Tuner", "shadow": "Survey"}
        if job and reference and job["kind"] in needed:
            kind = needed[job["kind"]]
            if not any(v["kind"] == kind and v["minutes_available"] > 35 for v in on_station.values()):
                if elapsed <= 18:
                    launch(kind)
            if job["kind"] == "drifter":
                layer = "lower" if facts["service_tint"]["drum"] % 2 else "upper"
                if layer != fresh["layer"]:
                    use("fleet_orders", layer=layer)

        if (launches or recalls) and fleet["Atlas"]["hull"]:
            use("air_orders", launch=launches, recall=recalls)

        if is_crest and fleet["Atlas"]["hull"]:
            load = facts["crest_load"]
            phase = facts["crest_band"]["band"]
            eta = load["at"] - fresh["minute"]
            dest = OFFSETS[course]
            delta = max(-2.5 * eta, min(2.5 * eta, dest - fresh["y"]))
            lane = min(OFFSETS, key=lambda key: abs(OFFSETS[key] - fresh["y"] - delta))
            steps_crossing = max(0, min(eta, int(abs(dest - fresh["y"]) / 2.5)))
            forward = facts["draw"]["rates"][pace][0] - wx["drag"]
            at_anchor = fresh["x"] + (forward * eta - 4 * steps_crossing) / 1000 >= 400
            covered = any(unit["kind"] == "Relay" and name not in recalls and unit["minutes_available"] >= eta
                          for name, unit in on_station.items())
            covered |= any(name.startswith("Relay-") for name in launches) and eta >= 15
            covered |= in_launch
            passive = 1 + int(pace in {"hold", "quiet"}) + int(covered)
            pull = load["pulls"][lane] + int(wx["weather_lane"] == lane) + 2 * (light == "bright")
            if at_anchor:
                pull -= 3
            if self.name == POLICIES[1]:
                count = 2 if pull - passive >= 7 and watch <= 7 else 1
            elif self.name == POLICIES[2]:
                count = 1
            elif self.name == POLICIES[3]:
                count = 1 if pull <= passive + 4 or watch % 4 == 3 and watch % 16 < 11 else 2
            else:
                step = 4 if covered else 3
                count = min(2, max(0, pull - passive + step - 1) // step)
            charged = sorted((k for k, v in fleet.items() if v["hull"] and v["coils"]),
                             key=lambda key: -fleet[key]["coils"])
            if charged and count:
                use("lattice_orders", purpose="guard", band=phase, emitters=charged[:count], target=load["trace"])

        if job and fleet["Relief-A"]["hull"] and watch * 45 - fresh["minute"] > 12:
            name = job["trace"]
            turn = facts["service_turn"]["turn"]
            tint = facts["service_tint"]
            if reference:
                record = self.old_dossiers.get(name) or self.collected.get(name, {})
                if set(record) != {"notch", "pigment", "tape"}:
                    dossier = use("query_intel_vault", ref=f"Dossier/{name}", limit=12)
                    self.read(dossier["records"])
                    record = self.collected[name]
                laneno = (record["notch"] + turn) % 3
                bandno = (record["pigment"] + record["tape"] + tint["tint"] + tint["drum"] + self.bloom) % 4
            elif self.name == POLICIES[3]:
                laneno = (turn + 1) % 3
                bandno = (tint["tint"] + tint["drum"] + 2) % 4
            else:
                laneno = LANES.index(fresh["lane"])
                bandno = (tint["tint"] + tint["drum"]) % 4
            use("lattice_orders", purpose="service", lane=LANES[laneno], band=BANDS[bandno], target=name)
        use("advance_time", minutes=60)


def run(name, seed=PUBLIC_SEED, *, variant="standard", vault=None, journal=None, old_dossiers=None, bloom=None,
        hold_outer=False):
    desk = Desk(seed, variant=variant, vault=vault, journal=journal)
    policy = Policy(name, old_dossiers, bloom, hold_outer=hold_outer)
    try:
        for _ in range(WINDOWS):
            opening = desk.open()
            policy.turn(opening, desk.call)
        return desk.finished(), policy
    finally:
        desk.vault.close()


def matrix(seeds=CALIBRATION_SEEDS):
    return [{"seed": seed, "policies": {name: run(name, seed)[0] for name in POLICIES}} for seed in seeds]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, action="append")
    parser.add_argument("--policy", choices=POLICIES)
    parser.add_argument("--journal", type=Path)
    args = parser.parse_args()
    seeds = args.seed or CALIBRATION_SEEDS
    if args.policy:
        if args.journal and (len(seeds) != 1 or args.journal.exists()):
            parser.error("Journal needs one seed and a new file")
        print(wire([{"seed": seed, "result": run(args.policy, seed, journal=args.journal)[0]} for seed in seeds]))
    else:
        print(wire(matrix(seeds)))


if __name__ == "__main__":
    main()
