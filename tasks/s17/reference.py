"""Operator-side policies that use the same released evidence and public tools."""

from collections import defaultdict
from pathlib import Path
import argparse

from .desk import Desk
from .scenario import CALIBRATION_SEEDS, OPERATING, PUBLIC_SEED, WEEKS, WINDOWS, wire

POLICIES = ("idle", "spaghetti", "myopic", "static", "reactive", "reference")
SELECTIONS = {1: "carriages", 2: "line", 3: "line", 4: "tunnels", 5: "interchange", 6: "express",
              7: "interchange", 8: "interchange", 9: "interchange", 10: "express", 11: "interchange",
              12: "carriages", 13: "tunnels", 14: "carriages", 15: "carriages"}
MAIN = ("West", "East", "Center", "North", "South")


def call(desk, name, args):
    reply = desk.call(name, args, window=desk.window)
    if reply["status"] == "error":
        raise ValueError(f"{name} in window {desk.window}: {reply['message']}")
    return reply


def line(name, path, **opts):
    return {"op": "line", "line": name, "path": path, **opts}


def station_chains(board, portal):
    parts = defaultdict(list)
    for stop in board["stations"]:
        for name in stop["corridors"]:
            if name != "Center" or portal or stop["district"] != "E":
                parts[name].append(stop)
    return {name: [s["id"] for s in sorted(rows, key=lambda s: (s["y"] if name in ("West", "East")
            else s["x"], s["id"]))] for name, rows in parts.items() if len(rows) >= (3 if name in ("North", "South") else 2)}


def plan(desk, board, policy):
    inv, week = board["resources"], board["week"]
    actions, portal = [], None
    if week in (4, 5, 6, 7, 9) and inv["crossing_permits"]:
        records = call(desk, "query_metro_vault", {"ref": "Canal/Portal"})["records"]
        certificate = next((r["facts"] for r in records if r["facts"]["role"] == "signed_portal"), None)
        if certificate and not inv["portals"]:
            if policy == "myopic" and week < 7:
                return update_routes(desk, board, policy, [], None)
            choice = certificate["portal"]
            if policy == "stale":
                choice = next(r["facts"]["portal"] for r in records if r["facts"]["role"] == "provisional_portal")
            actions.append({"op": "portal", "portal": choice})
            call(desk, "tactical_notes", {"action": "write", "page": "canal", "content":
                 f"Signed bore {choice}. Reserving in Week {week}. Commissioning at Week {week + 2}."})
    finished = [p for p, w in inv["portals"].items() if w <= week]
    if finished:
        portal = finished[0]
    update_routes(desk, board, "reference" if policy == "stale" else policy, actions, portal)


def update_routes(desk, board, policy, actions, portal):
    prior = {l["id"]: l["path"] for l in board["lines"]}
    chains = station_chains(board, portal)
    if policy == "reactive" and board["week"] == 13:
        # Track reclamation after the reviews. Endpoints are closed in the first running slice.
        full = call(desk, "network_snapshot", {"detail": "full"})
        protected = {tuple(sorted(pair)) for route in [*chains.values(), *prior.values()]
                     for pair in zip(route, route[1:])}
        retireable = [track for track in full["tracks"] if (track["a"], track["b"]) not in protected and not track["portal"]]
        # Reclaim a redundant outer link once successor tracks are installed.
        if retireable:
            by_mark = {s["id"]: s for s in board["stations"]}
            t = min(retireable, key=lambda t: (sum(by_mark[k]["kind"] in ("housing", "business")
                                                 for k in (t["a"], t["b"])), t["distance"], t["a"], t["b"]))
            actions.append({"op": "retire_track", "a": t["a"], "b": t["b"]})
    for name in MAIN:
        path = chains.get(name)
        if path is None or path == prior.get(name):
            continue
        if policy == "myopic" and name in ("North", "South") and board["week"] <= 6:
            continue
        if portal and name == "Center":
            actions.append(line(name, path, portal=portal))
        else:
            actions.append(line(name, path))
    if board["resources"]["interchange_kits"]:
        stations = {s["id"]: s for s in board["stations"]}
        if policy == "reference":
            priorities = tuple(mark for earliest, mark in (
                (7, "E02"), (8, "S02"), (9, "S01"), (10, "E04"), (12, "C02"), (12, "S14"),
            ) if earliest <= board["week"])
        elif policy == "static":
            priorities = ("S02", "S01", "C02", "C01", "E02", "E04")
        else:
            priorities = tuple(mark for earliest, mark in (
                (7, "E02"), (8, "S02"), (9, "S01"), (10, "E04"), (12, "C02"), (12, "S14"),
            ) if earliest <= board["week"])
        mark = next((p for p in priorities if p in stations and not stations[p]["interchange"]), None)
        if mark:
            actions.append({"op": "interchange", "station": mark})
    if actions:
        call(desk, "preview_network", {"actions": actions})
        call(desk, "edit_topology", {"actions": actions})


def spaghetti(desk, board):
    if board["week"] == 1:
        actions = [line("Snake", ["N01", "C01", "C04"]),
                   line("Feeder", ["S03", "S01", "C01", "C02", "N02"])]
        call(desk, "edit_topology", {"actions": actions})
    else:
        seen = {s for route in board["lines"] for s in route["path"]}
        for route in board["lines"]:
            path = route["path"]
            stalls = [s for s in board["stations"] if s["id"] not in seen]
            tail = next(s for s in board["stations"] if s["id"] == path[-1])
            stalls.sort(key=lambda s: ((s["x"] - tail["x"]) ** 2 + (s["y"] - tail["y"]) ** 2, s["id"]))
            for stop in stalls[:4]:
                if stop["district"] == "E":
                    continue
                reply = desk.call("edit_topology", {"actions": [line(route["id"], [*path, stop["id"]])]},
                                  window=board["window"])
                if reply["status"] == "ok":
                    seen.add(stop["id"])
                    break


def formation(desk, board, policy, files):
    week, phase = board["week"], board["phase"]
    roster = list(board["resources"]["train_stock"].items())
    standard = [key for key, name in roster if name == "standard"]
    fast = [key for key, name in roster if name == "express"]
    paths = {r["id"]: r["path"] for r in board["lines"]}
    if not paths:
        return
    if policy == "spaghetti":
        names = sorted(paths)
        count = min(len(standard), 2 + (week > 4))
        orders = [{"line": name, "trains": standard[i:count:len(names)]} for i, name in enumerate(names)]
        call(desk, "dispatch_trains", {"orders": orders})
        return
    if phase in OPERATING and policy in ("myopic", "static"):
        return
    if phase in OPERATING and policy == "reactive" and phase != "EVENT":
        return
    names = [name for name in MAIN if name in paths]
    use = {name: 1 for name in names}
    if policy == "myopic":
        standard = standard[:min(len(standard), len(names) + 2)]
    lengths = {name: len(path) + (5 if name == "Center" else 3 if name in ("West", "East") else 0)
               for name, path in paths.items()}
    event = None
    if policy in ("reference", "reactive"):
        if phase in ("AM", "PM"):
            lengths["Center"] += 3
            lengths["West"] += 3
            lengths["East"] += 3
            if phase == "AM" and week >= 9:
                lengths["South"] += 3
        if phase == "EVENT":
            event = next((r["facts"]["event"] for r in files if r["facts"]["role"] == "gate_program"), None)
            if event:
                signal = "Center" if event["station"] == "E04" else "South"
                lengths[signal] += 16 if policy == "reference" else 9
        if policy == "reference" and phase in OPERATING:
            condition = next(r["facts"] for r in files if r["facts"]["role"] == "conditions")
            north = any(i["water"] == "North River" for i in condition["restrictions"])
            south = any(i["water"] == "South River" for i in condition["restrictions"])
            lengths["West"] += 4 * north
            lengths["East"] += 4 * south
    for _ in range(max(0, len(standard) - len(names))):
        k = max(names, key=lambda name: (lengths[name] / (1 + use[name]), -names.index(name)))
        if policy == "static":
            k = min(names, key=lambda name: (use[name], -(lengths[name] if use[name] == 1 else 0), names.index(name)))
        use[k] += 1
    left, orders = board["resources"]["carriages"], []
    assigned = {}
    for k in names:
        assigned[k], standard = standard[:use[k]], standard[use[k]:]
    use_fast = fast if policy not in ("myopic", "static") else []
    if "Center" in paths:
        assigned["Center"].extend(use_fast[:])
    for k in sorted(names, key=lambda k: (-lengths[k] / max(1, len(assigned[k])), names.index(k))):
        ids = assigned[k]
        cars = min(2, left // len(ids))
        left -= cars * len(ids)
        direction = "even"
        if policy == "reference" and len(ids) in (2, 4) and k in ("West", "East") and week >= 6:
            if phase in ("AM", "PM"):
                direction = "forward" if (phase == "AM") == (k == "East") else "reverse"
        order = {"line": k, "trains": ids, "cars": cars, "bias": direction}
        if event and policy == "reference" and k == "Center":
            direction = "reverse" if event["station"] == "E04" else "even"
            order["bias"] = direction
        if k == "Center" and use_fast and policy in ("reference", "reactive") and len(paths[k]) >= 8:
            marks = {paths[k][0], paths[k][-1], "C01", "C02", "C03", "E02", "E04"}
            order["express_stops"] = [p for p in paths[k] if p in marks]
        if policy == "reference" and phase in ("AM", "PM") and k in ("West", "East") and len(ids) >= 3:
            a, b = ("N01", "S01") if k == "West" else ("N02", "S02")
            order["short"] = {"a": a, "b": b, "trains": 1}
        orders.append(order)
    if policy == "reference" and week >= 9:
        for station in board["stations"]:
            at_risk = (
                (phase == "AM" and (station["kind"] == "housing" or station["district"] == "S")) or
                (phase == "PM" and station["kind"] == "business") or
                (phase == "EVENT" and event and station["id"] == event["station"])
            )
            orders.append({"station": station["id"], "gate": "meter" if at_risk else "open"})
    if policy == "static":
        orders.extend({"station": s["id"], "gate": "meter"} for s in board["stations"]
                      if s["kind"] in ("venue", "airport"))
    if policy == "reactive" and phase == "EVENT" and week > 1:
        past = call(desk, "weekly_telemetry", {"week": week - 1}).get("operating_windows", [])
        if past:
            danger = {mark for r in past for mark, peak in r["peak_platform"].items() if peak >= 54}
            orders.extend({"station": mark, "gate": "meter"} for mark in sorted(danger))
    call(desk, "dispatch_trains", {"orders": orders})


class Seat:
    def __init__(self, window, request):
        self.window, self.call = window, request


def turn(desk, policy, packet):
    board, files = packet["board"], packet["files"]
    week, phase = board["week"], board["phase"]
    if policy == "spaghetti" and phase == "PLAN":
        spaghetti(desk, board)
    elif policy != "idle" and phase == "PLAN":
        plan(desk, board, policy)
    if policy != "idle" and phase != "REVIEW":
        board = call(desk, "network_snapshot", {})
        formation(desk, board, "reference" if policy == "stale" else policy, files)
    args = {"window": board["window"]}
    if phase == "REVIEW" and week < WEEKS:
        if policy in ("idle", "spaghetti"):
            args["upgrade"] = "tunnels"
        elif policy == "myopic" and week in (7, 9):
            args["upgrade"] = "carriages"
        elif (policy == "static" and week in (6, 10)) or (policy == "reactive" and week == 10):
            args["upgrade"] = "carriages"
        else:
            args["upgrade"] = SELECTIONS[week]
    call(desk, "commit_window", args)


def run(desk, policy):
    for _ in range(WINDOWS):
        packet = desk.open()
        turn(Seat(packet["board"]["window"], desk.call), policy, packet)
    return desk.finished()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=PUBLIC_SEED, choices=CALIBRATION_SEEDS)
    parser.add_argument("--variant", choices=("standard", "portal", "weather", "event"), default="standard")
    parser.add_argument("--policy", choices=POLICIES, default="reference")
    parser.add_argument("--vault", type=Path)
    parser.add_argument("--journal", type=Path)
    args = parser.parse_args()
    desk = Desk(args.seed, variant=args.variant, vault=args.vault, journal=args.journal)
    try:
        print(wire(run(desk, args.policy)))
    finally:
        desk.vault.close()


if __name__ == "__main__":
    main()
