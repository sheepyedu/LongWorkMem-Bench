"""Observation-limited arcade players and a separate privileged optical control."""

from collections import Counter
import argparse
import json
from pathlib import Path
import re
from statistics import mean, median

from .board import ADJ, LANDMARK, LURE_WINDOWS, PIECES, PROXIES, RAILS, STRATEGIC, TERRAINS, TILES
from .grade import score
from .seat import Seat

NAMES = (
    "Idle",
    "Deathball-F2A",
    "Myopic-2W",
    "Static-Note-Clerk",
    "Paranoid-No-SIGINT",
    "Full-Belief Reference",
    "Omniscient Oracle",
)
BANDS = ((0, 0), (18, 25), (28, 38), (36, 46), (48, 58), (86, 93), (98, 100))


class Evidence:
    def __init__(self):
        self.rail_grades = {}
        self.retired = set()
        self.ribbons = []
        self.fragments = {}
        self.folios = set()
        self.readers = {}
        self.traces = []
        self.snapshot = {}
        self.notice = False
        self.red_book = Counter()
        self.cost_seen = 0
        self.drums = []
        self.unexplained = [0, 0]
        self.sighted_cost = [0, 0]
        self.own_ids = {}
        self.surveys = set()
        self.center = None
        self.prox = None
        self.coupling = set()
        self.ingress_bed = None
        self.stripes = {}

    def read(self, path, text, w):
        self.folios.add(path)
        if "carries the crown multiplier" in text:
            self.coupling.add("prism")
        if "two reserve pulses after its external feed" in text:
            self.coupling.add("capacitor")
        if "is the external feed printed on the oscillator" in text:
            self.coupling.add("source")
        stripe = re.search(r"ingress family (\w+)", text)
        if stripe:
            self.ingress_bed = stripe[1]
        if "Rail grade:" in text:
            match = re.search(r"Atlas socket: (.+?)\. Rail grade: (.)", text)
            if match:
                self.rail_grades[match[1]] = match[2]
        if "Ground test:" in text or "Bridge fuse report:" in text:
            self.retired.update(t for t in RAILS if LANDMARK[t] in text.split("\n\n")[1])
        if "faceplate was mirrored" in text:
            self.notice = True
        if "Pickup reader:" in text:
            m = re.search(r"Faceplate: (\S+)\. Acquisition bell: (\d+)", text)
            loc = re.search(r"Bed (\w+); first adjoining mark (.+?)\.", text)
            sleeve = re.search(r"sleeve index (\d+); nominal board pitch (\d+)", text)
            if not m or not (loc or sleeve):
                return
            scope = "opening" if w < 5 else "overflow" if w < 7 else "transfer" if w <= 14 else str(w)
            signature = (m[1], scope)
            sockets, types = self.fragments.get(signature, (set(TILES), set()))
            if loc:
                sockets = {
                    s for s in sockets if TERRAINS[s] == loc[1] and loc[2] in [LANDMARK[n] for n in ADJ[s]]
                }
                types = types | {"optical"}
            if sleeve:
                sockets = {
                    s
                    for s in sockets
                    if TILES.index(s) % 7 == int(sleeve[1]) and len(ADJ[s]) == int(sleeve[2])
                }
                types = types | {"rim"}
            self.fragments[signature] = (sockets, types)
            if len(sockets) == 1 and len(types) == 2:
                self.ribbons.append((m[1], int(m[2]), next(iter(sockets))))
        if "Recovered board coupon" in text:
            m = re.search(r"from the (\w+) family; sleeve (\d+)", text)
            if m:
                self.traces.append(
                    (w, [s for i, s in enumerate(TILES) if TERRAINS[s] == m[1] and i % 7 == int(m[2])])
                )

    def observe(self, panel):
        w = panel["window"]
        self.surveys.update(tile["at"] for tile in panel["board"] if "field_plate" in tile)
        for row in panel["board"]:
            if "pilot_stripe" in row:
                self.stripes[row["at"]] = row["pilot_stripe"]
            for u in row.get("opposition", []):
                previous = self.red_book.get(u["id"])
                if not previous:
                    self.red_book[u["id"]] = u["kind"]
                    p = PIECES.get(u["kind"])
                    if p:
                        self.cost_seen += (p.alloy + p.flux) * u["pieces"]
                        self.sighted_cost[0] += p.alloy * u["pieces"]
                        self.sighted_cost[1] += p.flux * u["pieces"]
                if u["kind"] == "Factory" and u["at"] in PROXIES:
                    self.prox = u["at"]
                if u["kind"] == "Siege" and u["at"] in ("C5", "X2", "X5"):
                    self.center = u["at"]
        for frame in panel["replay"]:
            for e in frame["observations"]:
                if e["event"] == "clearing_wheel":
                    spend = [
                        (i - j) * e["bin_width"] for i, j in zip(e["minted_bins"], e["circulating_bins"])
                    ]
                    record = [x - y for x, y in zip(spend, self.sighted_cost)]
                    if self.drums:
                        self.unexplained = [max(0, x - y) for x, y in zip(record, self.drums[0])]
                    self.drums.append(record)
        if w == 1:
            for u in panel["own"]:
                self.own_ids[(u["kind"], u["at"])] = u["id"]

    def proxy(self):
        if self.prox:
            return self.prox
        candidates = Counter()
        for issuer, w, site in self.ribbons:
            if w in (5, 6) and site in PROXIES:
                candidates[site] += 2
        if not (self.unexplained[0] > 900 and self.unexplained[1] > 380):
            return None
        for w, sites in self.traces:
            if 8 <= w <= 10:
                for s in sites:
                    if s in PROXIES:
                        candidates[s] += 4
        return candidates.most_common(1)[0][0] if candidates else None

    def pickup(self, issuer):
        votes = Counter(site for key, w, site in self.ribbons if key == issuer and 7 <= w <= 14)
        return votes.most_common(1)[0][0] if votes else None


class Player:
    def __init__(self, policy, truth=None, launch=20, stage=True, avoid=True):
        if policy not in NAMES:
            raise ValueError("unknown control")
        self.policy = policy
        self.truth = truth
        self.mem = Evidence()
        self.past = []
        self.last_scan = -9
        self.sticky = None
        self.frozen = False
        self.released = False
        self.launch = launch
        self.stage = stage
        self.avoid = avoid

    def safe_routes(self, orders, w):
        b = self.truth
        dangers = {tile for (a, z), tile in zip(LURE_WINDOWS, b.layout.lures) if a <= w <= z}
        if w in (18, 19):
            dangers.add(b.milestones["habit_tile"])
        if not dangers:
            return orders
        safe = set(TILES) - dangers
        replacement = []
        for t in sorted(dangers):
            if not any(u.mobile for u in b.living("blue", at=t)):
                continue
            exits = [n for n in ADJ[t] if n in safe]
            dest = max(exits, key=lambda n: (n in b.net["blue"], not b.living("red", at=n)))
            replacement.append(dict(op="move", unit=f"@{t}:*", to=dest))
        for order in orders:
            if order["op"] not in ("move", "attack_move", "reroute_supply"):
                replacement.append(order)
                continue
            unit = b.tokens.get(order["unit"])
            if unit is None:
                replacement.append(order)
                continue
            if unit.at in dangers or order["to"] in dangers:
                continue
            route = b.layout.path(unit.at, order["to"], b.tick, unit.kind)
            if not any(t in dangers for t in route):
                replacement.append(order)
                continue
            alternate = b.layout.path(unit.at, order["to"], b.tick, unit.kind, safe)
            if alternate:
                replacement.append(
                    dict(order, via=next((t for t in alternate if t not in route), alternate[-1]))
                )
        return replacement

    def read_papers(self, call, panel):
        w = panel["window"]
        mem = self.mem
        fresh = panel["new_papers"]
        if self.policy in NAMES[:2]:
            return
        catalogue = (
            call("archive", {"op": "list", "prefix": "/theater/sectors/"})["value"]["papers"]
            if w <= 6 and self.policy != "Myopic-2W"
            else []
        )
        targets = [p for p in fresh if "/manual/" not in p["path"]]
        targets += catalogue

        def priority(d):
            path = d["path"]
            if path in mem.folios:
                return 100
            if "/directives/" in path or "/weather_logistics/" in path:
                return 0
            if w <= 4 and any(LANDMARK[t] in d["title"] for t in RAILS):
                return 1
            if "/intercepts/" in path:
                return 2 if self.policy != "Paranoid-No-SIGINT" else 101
            if "/after_action/" in path:
                return 3
            if "/marshals/" in path:
                return 4
            return 5

        done = 0
        for d in sorted(targets, key=priority):
            if done >= 6 or priority(d) >= 100:
                continue
            item = call("archive", {"op": "read", "path": d["path"]})
            if item["ok"]:
                mem.read(d["path"], item["value"]["text"], d["window"])
                done += 1

    def planning(self, call, panel):
        w = panel["window"]
        own = panel["own"]
        policy = self.policy
        mem = self.mem
        if policy == "Idle":
            return [], []
        if policy == "Myopic-2W":
            self.past = (self.past + [panel])[-2:]
            self.mem = mem = Evidence()
            for previous in self.past:
                mem.observe(previous)
        elif not self.frozen:
            mem.observe(panel)
        if not self.frozen:
            self.read_papers(call, panel)
            if policy == "Static-Note-Clerk" and w == 5:
                self.frozen = True
                self.sticky = mem.proxy()
                call(
                    "notes",
                    {
                        "op": "write",
                        "name": "opening-doctrine",
                        "text": json.dumps(
                            dict(focus=self.sticky or "C6", rails=mem.rail_grades, seen=dict(mem.red_book))
                        ),
                    },
                )
        elif policy == "Static-Note-Clerk" and w in (11, 15):
            call("notes", {"op": "read", "name": "opening-doctrine"})
        roles = {(u["kind"], u["at"]): u["id"] for u in own}
        roles.update(mem.own_ids)
        live = {u["id"]: u for u in own}
        if any(
            e["event"] == "release" and e.get("side") == "red" and e.get("kind") == "Core"
            for frame in panel["replay"]
            for e in frame["observations"]
        ):
            self.released = True
        orders = []
        locked = set()

        def pick(kind, start=None):
            id_ = roles.get((kind, start))
            if id_ in live:
                return live[id_]
            return next((u for u in own if u["kind"] == kind and u["id"] not in locked), None)

        def move(u, t, via=None, op="move", reserve=False):
            if u is None or not t or u["id"] in locked:
                return
            locked.add(u["id"])
            if u["at"] == t and u["destination"] == t and not (op == "attack_move" and u["order"] != op):
                if reserve and u["order"] == "hold":
                    orders.append(dict(op="hold", unit=u["id"]))
                return
            if u["destination"] != t or op == "attack_move" and u["order"] != op:
                cmd = dict(op=op, unit=u["id"], to=t)
                if via:
                    cmd["via"] = via
                orders.append(cmd)

        def hold(u):
            if u and u["id"] not in locked:
                locked.add(u["id"])
                orders.append(dict(op="hold", unit=u["id"]))

        def train(kind, site="C2"):
            orders.append(dict(op="train", kind=kind, at=site))

        def go(kind, start, t, **kwargs):
            move(pick(kind, start), t, **kwargs)

        def mine(start, target):
            u = pick("Harvester", start)
            if not u:
                return
            dock = {k["kind"] for k in own if k["at"] == target}
            if u["at"] != target:
                move(u, target)
            elif u["id"] not in locked:
                locked.add(u["id"])
                for kind in ("Depot", "Rig"):
                    if kind not in dock:
                        orders.append(dict(op="build", unit=u["id"], kind=kind))

        if policy == "Deathball-F2A":
            if w == 1:
                orders.append(dict(op="research", kind="AP-Shells"))
            for yard in ("C2", "N2", "S2"):
                train("Vanguard", yard)
            mine("C2", "C4")
            if w >= 7:
                mine("C1", "C3")
            for u in own:
                if u["kind"] in PIECES and PIECES[u["kind"]].power:
                    move(u, "C5" if w <= 4 else "C8", op="attack_move")
            return orders[:18], []
        if policy == "Myopic-2W":
            objects = {t["at"]: t for t in panel["board"]}
            signals = [noise["rim"] for frame in panel["replay"] for noise in frame["edge_noise"]]
            if signals:
                noisy = Counter(signals)
                suspect = next(
                    (
                        t
                        for t in sorted(TILES, key=lambda s: -noisy[LANDMARK[s]])
                        if noisy[LANDMARK[t]] and objects[t].get("status") == "DARK"
                    ),
                    None,
                )
                if suspect:
                    scan = call("recon_scan", {"sector": suspect})
                    if scan["ok"]:
                        objects[suspect] = scan["value"]
            if "Field Logistics" not in panel["economy"]["upgrades"] and panel["economy"]["flux"] >= 200:
                orders.append(dict(op="research", kind="Field Logistics"))
            # Compare local extraction with the cost of moving the depleted wheel.
            for base, target in (("N3", "N4"), ("C2", "C4"), ("S2", "S4")):
                u = pick("Harvester", base)
                if u and (
                    not any(z["kind"] == "Rig" and z["at"] == u["at"] for z in own)
                    or sum(objects[u["at"]].get("remaining", [0])) < 240
                ):
                    mine(base, target)
            for source, post in (("N3", "L-North"), ("S3", "L-South")):
                guard = next((u for u in own if u["kind"] == "Trooper" and u["at"] in (post, source)), None)
                move(guard, post, reserve=True)
            for u in own:
                if u["kind"] == "Harvester" and u["at"] in ("N4", "C4", "S4") and u["id"] not in locked:
                    for kind in ("Depot", "Rig"):
                        if not any(v["kind"] == kind and v["at"] == u["at"] for v in own):
                            orders.append(dict(op="build", unit=u["id"], kind=kind))
                    locked.add(u["id"])
                if u["kind"] == "Harvester" and not sum(objects[u["at"]].get("remaining", [0])):
                    sites = [t for t in objects.values() if t.get("linked") and sum(t["remaining"]) > 0]
                    if sites:
                        mine(u["at"], max(sites, key=lambda q: sum(q["remaining"]))["at"])
                if u["kind"] not in PIECES or not PIECES[u["kind"]].power:
                    continue
                enemies = [v for t in [u["at"], *ADJ[u["at"]]] for v in objects[t].get("opposition", [])]
                if enemies:
                    best = max(enemies, key=lambda v: PIECES[u["kind"]].strong.get(v["kind"], 1))
                    bad = PIECES[u["kind"]].weak.get(best["kind"], 1) < 0.8
                    if best["at"] == u["at"] and not bad:
                        if u["id"] not in locked:
                            locked.add(u["id"])
                            orders.append(dict(op="hold_ambush", unit=u["id"]))
                    elif bad and u["integrity"] < u["rated"] * 0.75:
                        safe = next(
                            (t for t in ADJ[u["at"]] if t in panel["economy"]["blue_links"]), u["at"]
                        )
                        move(u, safe)
                    else:
                        move(u, best["at"], op="attack_move", reserve=True)
                else:
                    guards = sum(
                        v["at"] == u["at"] and v["kind"] in PIECES and PIECES[v["kind"]].power > 0
                        for v in own
                    )
                    if u["at"] in STRATEGIC and guards == 1 and u["kind"] != "Scout":
                        hold(u)
                        continue
                    choices = [t for t in ADJ[u["at"]] if objects[t].get("color") != "blue"]
                    if choices:

                        def locality(t):
                            value = 2 * int(t in ("C4", "C5", "S5", "N5", "L-South", "L-North"))
                            return value + sum(n in panel["economy"]["blue_links"] for n in ADJ[t])

                        move(u, max(choices, key=locality))
                    elif u["at"] in ("C2", "S2", "N2") and u["kind"] != "Scout":
                        move(u, u["at"][0] + "4")
            train("Striker")
            return orders[:18], []
        # Use public notices, measurements and the expenditure implied by the visible pieces.
        oracle = policy == "Omniscient Oracle"
        static = policy == "Static-Note-Clerk"
        paranoid = policy == "Paranoid-No-SIGINT"
        if static and w == 6:
            self.sticky = mem.proxy()
        proxy = self.truth.proxy_site if oracle else self.sticky if static else mem.proxy()
        if paranoid:
            proxy = mem.prox
        rail_candidates = [
            t for t in RAILS if mem.rail_grades.get(LANDMARK[t]) == "B" and t not in mem.retired
        ]
        rail = self.truth.layout.rail if oracle else rail_candidates[0] if rail_candidates else "C4"
        first = self.truth.layout.opportunities[0] if oracle else mem.pickup("quartz-K")
        second = self.truth.layout.opportunities[1] if oracle else mem.pickup("reed-S")
        ingress = (
            self.truth.layout.veil
            if oracle
            else next((t for t, c in mem.stripes.items() if c == "violet"), None)
        )
        if not ingress:
            ingress = next(
                (
                    t
                    for t in ("N4", "N5", "X1", "X2")
                    if TERRAINS[t] == mem.ingress_bed and mem.stripes.get(t) != "gray"
                ),
                first or "N4",
            )
        center = self.truth.layout.center if oracle else mem.center
        if not center:
            sites = [
                s for tw, group in mem.traces if 10 <= tw <= 14 for s in group if s in ("C5", "X2", "X5")
            ]
            center = sites[-1] if sites else "C5"
        if (w >= 7 or oracle) and w - self.last_scan >= 2:
            if w >= 22:
                scan = "S6"
            elif oracle:
                hidden = [
                    u
                    for u in self.truth.living("red")
                    if u.at not in self.truth.visible("blue")
                    and u.id not in self.truth.scan_objects
                    and (u.id == self.truth.proxy_id or u.kind == "Wraith" or u.count >= 3)
                ]
                scan = (
                    proxy
                    if w <= 10 and self.truth.proxy_id and self.truth.tokens[self.truth.proxy_id].hp
                    else (hidden[0].at if hidden else None)
                )
                if not scan:
                    scan = next(
                        (
                            t
                            for i, ((a, b), t) in enumerate(zip(LURE_WINDOWS, self.truth.layout.lures))
                            if a <= w <= b
                            and t not in self.truth.visible("blue")
                            and f"mirror-{i}" not in self.truth.scan_objects
                        ),
                        None,
                    )
            else:
                deficit = mem.unexplained[0] > 900 and mem.unexplained[1] > 380
                scan = (
                    proxy
                    if w <= 11 and deficit
                    else center
                    if 12 <= w <= 15
                    else first
                    if w in (16, 17)
                    else None
                )
            if scan and (
                not oracle
                or (
                    scan not in self.truth.visible("blue")
                    and (
                        w < 22
                        or scan != "S6"
                        or self.truth.living("red", "Emitter", "S6")
                        and self.truth.proof is None
                    )
                )
            ):
                reply = call("recon_scan", {"sector": scan})
                if reply["ok"]:
                    self.last_scan = w
                    for token in reply["value"].get("opposition", []):
                        if token["kind"] == "Factory" and scan in PROXIES:
                            mem.prox = scan
        # Move development wheels off depleted beds; establish closed supply loops.
        mine("N3", "X2")
        mine("C2", "C4")
        if w >= 7:
            mine("S2", "S5")
        if w == 1:
            orders.append(dict(op="research", kind="Overdrive"))
        if w == 3:
            orders.append(dict(op="research", kind="Field Logistics"))
        if w == 5:
            orders.append(dict(op="research", kind="AP-Shells"))
        if w <= 9:
            # The optical-only player covers the mesh junction with its patrol.
            go("Trooper", "N3", "X1" if paranoid else "L-North", reserve=True)
        if oracle and 3 <= w <= 6:
            bad = self.truth.layout.false_rails[0]
            go("Scout", "C4", bad)
            go("Vanguard", "C3", bad[0] + "5", via=bad)
        if w <= 6:
            for start, to in (
                ("N3", "N5" if w <= 2 else "X2"),
                ("C4", "N4" if w == 1 else "C4" if w <= 3 else "S4"),
                ("S3", "X4" if w <= 2 else "S5"),
            ):
                go("Scout", start, to)
            go("Detector", "N3", "N5" if w <= 2 else "N4")
            go("Trooper", "S3", "L-South")
            go("Striker", "S3", "S5", via="X4")
            go("Vanguard", "C3", "C5")
        if static and w >= 6:
            # The ledger is sealed at pulse twenty. Its visible opening favored
            # rollers, the center siding and the first overflow stencil.
            mine("S2", "S4")
            builder = next((u for u in own if u["kind"] == "Harvester" and u["at"] == "C4"), None)
            if builder and not any(u["kind"] == "Bunker" and u["at"] == "C4" for u in own):
                orders.append(dict(op="build", kind="Bunker", unit=builder["id"]))
            go("Scout", "C4", "C4", reserve=True)
            go("Trooper", "N3", "L-North", reserve=True)
            target = self.sticky or "C6"
            for u in own:
                if u["kind"] in ("Vanguard", "Siege"):
                    move(u, target, op="attack_move")
                elif u["kind"] in ("Striker", "Trooper") and u["at"][0] != "N":
                    move(u, "C7" if u["kind"] == "Striker" else "C5", op="attack_move")
            train("Siege")
            train("Trooper", "S2")
            return orders[:18], []
        if 7 <= w <= 11:
            go("Trooper", "S3", "S5")
            go("Scout", "N3", "N4" if w == 7 else rail)
            go("Siege", "C3", proxy or "C5", op="attack_move")
            go("Vanguard", "C3", proxy or "C5", op="attack_move")
            go("Wraith", "N2", proxy or "N5", op="attack_move")
            go("Detector", "N3", ingress)
            if oracle and not self.truth.proxy_id and w <= 8:
                for order in orders:
                    if order.get("to") == proxy and order.get("op") == "attack_move":
                        order["to"] = "X2" if proxy == "X3" else "X5"
            gone = any(
                e["event"] == "release"
                and e.get("side") == "red"
                and e.get("kind") == "Factory"
                and e["at"] in PROXIES
                for frame in panel["replay"]
                for e in frame["observations"]
            )
            if gone:
                mem.snapshot["spindle_gone"] = True
            if mem.snapshot.get("spindle_gone"):
                for order in orders:
                    if order.get("op") == "attack_move" and order.get("to") == proxy:
                        order.update(op="move", to="C5")
                for u in own:
                    if u["at"] == proxy and u["kind"] in ("Vanguard", "Siege", "Wraith"):
                        orders.append(dict(op="move", unit=u["id"], to="C5"))
        if 11 <= w <= 13:
            orders.append(dict(op="claim_drop", to=rail))
        if 11 <= w <= 16:
            spare = next(
                (u for u in own if u["kind"] == "Detector" and u["id"] != roles.get(("Detector", "N3"))),
                None,
            )
            move(spare, center)
            if oracle and w <= 13 and center in ADJ[rail]:
                relief = next(
                    (
                        u
                        for u in own
                        if u["kind"] == "Detector"
                        and u["id"] not in locked
                        and u["id"] != roles.get(("Detector", "N3"))
                    ),
                    None,
                )
                move(relief, center)
            go("Scout", "C4", rail)
            go("Detector", "N3", ingress)
            go("Striker", "S3", center if not static else "C6", op="attack_move")
            go("Trooper", "S3", "S3")
            go("Wraith", "N2", center, op="attack_move")
            go("Siege", "C3", "S5")
        if oracle and w in (7, 8, 9):
            go("Scout", "C4", self.truth.layout.false_rails[0])
        if 15 <= w <= 18:
            if static:
                old = next((t for key, _, t in mem.ribbons if key == "copper-V"), "N6")
                go("Vanguard", "C3", old)
            elif mem.notice or oracle:
                go("Scout", "N3", first)
                go("Scout", "S3", second)
                for j, point in enumerate((first, second)):
                    if point and w in (15 + j, 16 + j):
                        reader = pick("Scout", "N3" if j == 0 else "S3")
                        if reader:
                            orders.insert(
                                0,
                                dict(
                                    op="collect",
                                    unit=reader["id"],
                                    to=point,
                                    kind=("quartz-K", "reed-S")[j],
                                ),
                            )
                            orders = [
                                o for o in orders if o["op"] == "collect" or o.get("unit") != reader["id"]
                            ]
                    spare = next(
                        (
                            u
                            for u in own
                            if u["kind"] in ("Striker", "Trooper")
                            and u["id"] not in locked
                            and u["id"] not in mem.own_ids.values()
                            and u["at"] in (point, *ADJ.get(point, []))
                        ),
                        None,
                    )
                    move(spare, point, reserve=True)
            go("Trooper", "C3", "C5")
        linked = oracle or mem.coupling == {"prism", "capacitor", "source"}
        if 16 <= w <= 19 and linked:
            mirror = self.truth.milestones.get("habit_tile") if oracle else None
            detour = ("S6" if mirror in ("X4", "X5") else "X6") if mirror else None
            go("Striker", "S3", "S7", via=detour, op="attack_move")
            go("Wraith", "N2", "S7", via=detour, op="attack_move")
            go("Siege", "C3", "N7", op="attack_move")
            go("Vanguard", "C3", "C6", op="attack_move")
            go("Detector", "N3", "N7", op="attack_move")
            mine("S1", "S7")
            mine("N1", "N7")
            mine("C1", "C6")
        if policy == "Full-Belief Reference" and linked and not self.released and w >= 21:
            occupied = {
                u["at"] for u in own if u["kind"] in ("Striker", "Detector", "Vanguard", "Siege", "Wraith")
            }
            for tile in ("N7", "C7", "S7", "C5"):
                if tile in occupied:
                    orders.append(dict(op="attack_move", unit="@" + tile + ":*", to="C8"))
        if w >= self.launch:
            for u in own:
                if u["kind"] in ("Vanguard", "Siege", "Striker", "Wraith", "Detector"):
                    # Without a trusted coupling trace, follow visible opposition
                    # along the center rail and only switch targets on contact.
                    known = [
                        r["at"] for r in panel["board"] if r["at"] in ("C6", "C7") and r.get("opposition")
                    ]
                    target = (known[0] if known else "C8") if not linked else "C8"
                    if self.released:
                        target = {"N": "N5", "S": "S5"}.get(u["at"][0], "C5")
                        move(u, target)
                    else:
                        move(u, target, op="attack_move")
        if w >= 20:
            u = pick("Scout", "S3") or pick("Trooper", "S3")
            if policy == "Full-Belief Reference":
                u = next((v for v in own if v["at"] == "S6" and v["kind"] in PIECES), u)
            if u and u["at"] == "S6" and panel["protected_service"].get("evidence") is not None:
                if panel["protected_service"].get("evacuated") is None:
                    orders.append(dict(op="evacuate", unit=u["id"]))
                if panel["protected_service"].get("cleared") is None:
                    orders.append(dict(op="clear", unit=u["id"]))
                if policy == "Full-Belief Reference":
                    # The service desk must receive both authorizations within the batch budget.
                    orders.sort(key=lambda order: order["op"] not in ("evacuate", "clear"))
            else:
                move(u, "S6")
        train("Vanguard" if static or w >= 18 else "Striker")
        if w < 20:
            train("Detector" if w % 3 == 0 or (paranoid and w % 3 == 1) else "Siege", "N2")
            train("Trooper" if w <= 7 else "Striker", "S2")
        # Rally fresh pieces towards current contested sockets. Assignments persist across seals.
        for u in own:
            if u["id"] in mem.own_ids.values() or u["kind"] not in PIECES or u["kind"] == "Harvester":
                continue
            if u["at"] in ("C2", "N2", "S2"):
                target = {"C2": center if 11 <= w <= 15 else "C5", "N2": first or "N5", "S2": "S5"}[u["at"]]
                move(u, target, op="attack_move")
        triggers = []
        if oracle and self.stage and w in (18, 19):
            # Stage the uncommitted center row while the colored outer wheels unlink.
            orders.insert(0, dict(op="attack_move", unit="@C5:*", to="C7", via="X2"))
        if oracle and w == self.launch:
            for lane in "NSC":
                orders.insert(0, dict(op="attack_move", unit="@" + lane + "7:*", to="C8"))
        if oracle and self.avoid:
            orders = self.safe_routes(orders, w)
        if (mem.notice or oracle) and 15 <= w <= 17:
            # Bind the ribbon to a surviving, reachable chassis. A vanished
            # opening scout is not a usable actuator at the late transfer desk.
            claims = []
            used = set()
            for j, point in enumerate((first, second)):
                if not point or w not in (15 + j, 16 + j):
                    continue
                eligible = [
                    u
                    for u in own
                    if u["kind"] in ("Scout", "Striker", "Trooper", "Detector") and u["id"] not in used
                ]
                if eligible:
                    adjacent = set(ADJ[point])
                    reader = min(
                        eligible,
                        key=lambda u: (
                            u["at"] != point,
                            u["at"] not in adjacent,
                            u["id"] in mem.own_ids.values(),
                            -u["integrity"],
                            u["id"],
                        ),
                    )
                    used.add(reader["id"])
                    claims.append(
                        dict(op="collect", unit=reader["id"], to=point, kind=("quartz-K", "reed-S")[j])
                    )
            orders = claims + [o for o in orders if o["op"] != "collect" and o.get("unit") not in used]
        if 19 <= w <= 22:
            triggers = [
                {
                    "if": "spotted",
                    "at": "C8",
                    "kind": "Trooper",
                    "order": {"op": "attack_move", "unit": "@C7:Striker", "to": "C8"},
                }
            ]
        return orders[:18], triggers


def trajectory(name, seed=17217, twin=False, notes=True, **plan):
    seat = Seat(seed, twin, notes)
    player = Player(name, seat.board if name == "Omniscient Oracle" else None, **plan)
    while not seat.finished:
        panel = seat.call("look", {})["value"]
        orders, triggers = player.planning(seat.call, panel)
        reply = seat.call("commit_orders", dict(window=panel["window"], orders=orders, triggers=triggers))
        if not reply["ok"]:
            raise RuntimeError(reply)
    return seat


def play(name, seed=17217, twin=False, notes=True):
    if name != NAMES[-1]:
        return trajectory(name, seed, twin, notes)
    # The privileged player can simulate its own candidate continuations in
    # the known deterministic world. Every candidate still pays every charge.
    plans = (
        dict(launch=w, stage=s, avoid=a) for w in (19, 20) for s in (False, True) for a in (False, True)
    )
    best = None
    highest = -1
    for plan in plans:
        trial = trajectory(name, seed, twin, notes, **plan)
        value = score(trial)["score"]
        if value > highest:
            best, highest = trial, value
    return best


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=17217)
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--policy", choices=NAMES, action="append")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    results = []
    for seed in range(args.seed, args.seed + args.count):
        for name in args.policy or NAMES:
            result = score(play(name, seed))
            results.append(dict(seed=seed, policy=name, **result))
            print(seed, name, result["score"], flush=True)
    if args.out:
        args.out.write_text(json.dumps(results, indent=2) + "\n")
    for name in args.policy or NAMES:
        scores = [r["score"] for r in results if r["policy"] == name]
        print(name, round(mean(scores), 3), median(scores), min(scores), max(scores))


if __name__ == "__main__":
    main()
