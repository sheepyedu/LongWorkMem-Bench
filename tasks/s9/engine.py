"""Deterministic integer board referee. Blue and red use the same press and exchange rules."""

from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from math import ceil
from . import BOARD_V1, BOARD_V2
from .board import (
    ADJ,
    LANDMARK,
    LURE_WINDOWS,
    NORTHERN,
    PIECES,
    PROTECTED,
    STRATEGIC,
    STRUCTURES,
    TECH,
    TERRAINS,
    TILES,
    Layout,
    socket_name,
)

BLUE, RED = "blue", "red"
OTHER = {BLUE: RED, RED: BLUE}
HOME = {BLUE: "C1", RED: "C8"}


@dataclass
class Token:
    id: str
    side: str
    kind: str
    at: str
    hp: int
    capacity: int
    count: int
    label: str
    dest: str = ""
    via: str = ""
    progress: int = 0
    dry: int = 0
    still: int = 0
    assigned: bool = False
    duty: str = "hold"
    ammo: int = 4
    aim: str = ""
    ribbon: str = ""
    charged_at: int = -5

    @property
    def mobile(self):
        return self.kind in PIECES

    def info(self, own=False):
        data = {
            "id": self.id,
            "kind": self.kind,
            "at": self.at,
            "integrity": self.hp,
            "rated": self.capacity,
            "pieces": ceil(self.hp / (PIECES[self.kind].hp if self.mobile else self.capacity)),
        }
        if own and self.mobile:
            data.update(
                order=self.duty,
                destination=self.dest or self.at,
                via=self.via or None,
                drive=self.progress,
                dry=self.dry,
                anchored=self.still,
                charge=self.ammo,
            )
        return data


class Board:
    def __init__(self, seed=17217, twin=False, *, edition=BOARD_V2):
        if edition not in (BOARD_V1, BOARD_V2):
            raise ValueError("unknown board edition")
        self.edition = edition
        self.layout = Layout(seed, twin)
        self.tick = 0
        self.window = 1
        self.stock = {t: list(self.layout.mine(t)) for t in TILES}
        self.color = {t: None for t in TILES}
        self.tokens = {}
        self.serial = Counter()
        self.balances = {s: [1550, 920] for s in OTHER}
        self.tech = {s: set() for s in OTHER}
        self.jobs = []
        self.local_credit = {}
        self.gross = {s: [0, 0] for s in OTHER}
        self.events = []
        self.tape = []
        self.drive_readings = {}
        self.scans = {}
        self.scan_objects = set()
        self.mirrors = {}
        self.energy = 24
        self.last_scan = -10
        self.last_seen = {}
        self.triggers = []
        self.history = deque(maxlen=25)
        self.seals = []
        self.claim = self.proof = self.evacuated = self.cleared = None
        self.booked_at = self.delivered_at = self.decoded_at = None
        self.breaches = self.fork = self.reel = 0
        self.habits = Counter()
        self.proxy_site = self.layout.proxy
        self.proxy_id = None
        self.proxy_count = 0
        self.feed_down = 0
        self.blue_feed_down = 0
        self.anchor_removed = self.prism_removed = self.core_touch = None
        self.core_out = {}
        self.milestones = {}
        self.orders_this_window = []
        self.red_modes = {}
        self.intel = {}
        self.min_core = 720
        self.checked = set()
        self.cut_nodes = {}
        self.listener_streak = 0
        self.frames = []
        self.seen_forensics = {}
        self._opening()
        self.civic_bonds = {s: self.pay(s, STRUCTURES["Emitter"][:2]) for s in OTHER}
        self.net = {s: self.network(s) for s in OTHER}

    def _opening(self):
        for s in OTHER:

            def tile(lane, i):
                return lane + str(i if s == BLUE else 9 - i)

            for lane in "NCS":
                for i in (1, 2, 3):
                    self.color[tile(lane, i)] = s
                self.make(s, "Rig", tile(lane, 1), 1, "home rig")
                self.make(s, "Harvester", tile(lane, 1), 1, "first wheel")
                self.make(s, "Rig", tile(lane, 2), 1, "second rig")
                self.make(s, "Harvester", tile(lane, 2), 1, "second wheel")
                self.make(s, "Factory", tile(lane, 2), 1, lane + " press")
                self.make(s, "Scout", tile(lane, 3), 1, lane + " reader")
                self.make(s, "Trooper", tile(lane, 3), 3, lane + " pawns")
            self.make(s, "Core", HOME[s], 1, "crown")
            self.make(s, "Lab", tile("C", 2), 1, "lab")
            self.make(s, "Vanguard", tile("C", 3), 4, "center rollers")
            self.make(s, "Siege", tile("C", 3), 3, "center oscillators")
            self.make(s, "Striker", tile("S", 3), 3, "reed wheels")
            self.make(s, "Detector", tile("N", 3), 3, "prism readers")
            self.make(s, "Wraith", tile("N", 2), 2, "veil")
            self.make(s, "Depot", tile("S", 2), 1, "amber feed")
            self.make(s, "Relay", tile("N", 2), 1, "prism")
            self.make(s, "Bunker", tile("C", 2), 1, "pendulum")
            next(u for u in self.living(s, "Scout") if u.label == "C reader").at = tile("C", 4)
        # A portable press kit is part of both teams' opening inventory.
        self.make(RED, "Harvester", "N6", 1, "socket tender")
        self.make(BLUE, "Harvester", "N3", 1, "socket tender")
        self.make(RED, "Harvester", "S6", 1, "socket tender")
        self.make(BLUE, "Harvester", "S3", 1, "socket tender")

    def make(self, side, kind, at, count, label):
        self.serial[side] += 1
        id_ = f"{side[0]}{self.serial[side]:02d}"
        hp = PIECES[kind].hp if kind in PIECES else STRUCTURES[kind][2]
        token = Token(id_, side, kind, at, hp * count, hp * count, count, label)
        self.tokens[id_] = token
        return token

    def living(self, side=None, kind=None, at=None):
        return [
            u
            for u in self.tokens.values()
            if u.hp > 0
            and (not side or u.side == side)
            and (not kind or u.kind == kind)
            and (not at or u.at == at)
        ]

    def record(self, event, **fields):
        row = dict(tick=self.tick, window=self.window, event=event, **fields)
        self.events.append(row)
        return row

    def network(self, side, restored=()):
        enemy = {u.at for u in self.living(OTHER[side]) if u.mobile and PIECES[u.kind].power}
        allowed = ({t for t in TILES if self.color[t] == side} - enemy) | set(restored)
        roots = {u.at for u in self.living(side) if u.kind in ("Core", "Depot")} & allowed
        result = set(roots)
        q = deque(sorted(roots))
        while q:
            t = q.popleft()
            for n in ADJ[t]:
                if n in allowed and n not in result and self.layout.connected(t, n, self.tick):
                    result.add(n)
                    q.append(n)
        return result

    def visible(self, side):
        return {u.at for u in self.living(side)} | (
            {t for t, v in self.scans.items() if v >= self.tick} if side == BLUE else set()
        )

    def detected(self, side, at):
        return (side == BLUE and self.scans.get(at, -1) >= self.tick) or any(
            u.at == at or at in ADJ[u.at] for u in self.living(side, "Detector")
        )

    def see(self, u, side):
        return u.at in self.visible(side) and (not self.veiled(u) or self.detected(side, u.at))

    def veiled(self, u):
        return u.kind == "Wraith" or (
            u.kind == "Siege" and u.still >= 2 and "Thermal Cloak" in self.tech[u.side]
        )

    def pay(self, side, costs):
        wallet = self.balances[side]
        if any(wallet[i] < v for i, v in enumerate(costs)):
            return False
        for i, v in enumerate(costs):
            wallet[i] -= v
        return True

    def enqueue(self, side, kind, station, label="press"):
        p = PIECES.get(kind)
        if (
            p is None
            or not station
            or station.side != side
            or station.hp <= 0
            or station.kind not in ("Core", "Factory")
        ):
            return False
        if any(j["station"] == station.id for j in self.jobs):
            return False
        credit = self.local_credit.get(station.id, [0, 0])
        paid = [min(credit[i], amount) for i, amount in enumerate((p.alloy, p.flux))]
        if not self.pay(side, (p.alloy - paid[0], p.flux - paid[1])):
            return False
        for i, amount in enumerate(paid):
            credit[i] -= amount
        self.jobs.append(
            dict(side=side, kind=kind, station=station.id, ready=self.tick + p.build, label=label)
        )
        self.record("debit", side=side, at=station.at, kind=kind, alloy=p.alloy, flux=p.flux)
        return True

    def develop(self, side, tech):
        if tech not in TECH or tech in self.tech[side] or not self.living(side, "Lab"):
            return False
        if any(j["kind"] == tech and j["side"] == side for j in self.jobs) or not self.pay(
            side, TECH[tech]
        ):
            return False
        lab = self.living(side, "Lab")[0]
        self.jobs.append(dict(side=side, kind=tech, station=lab.id, ready=self.tick + 4, label="lab"))
        self.record("debit", side=side, at=lab.at, kind=tech, alloy=TECH[tech][0], flux=TECH[tech][1])
        return True

    def build(self, u, kind, label="built"):
        if kind == "Satellite":
            if not u or u.hp <= 0 or u.kind != "Harvester" or u.at[0] != "X" or self.color[u.at] != u.side:
                return None
            if (
                self.living(u.side, "Factory", u.at)
                or self.living(u.side, "Rig", u.at)
                or not self.pay(u.side, (1800, 900))
            ):
                return None
            press = self.make(u.side, "Factory", u.at, 1, label)
            self.make(u.side, "Rig", u.at, 1, "satellite rig")
            self.local_credit[press.id] = [1500, 790]
            self.record("build", side=u.side, at=u.at, kind="Factory", id=press.id, alloy=1800, flux=900)
            return press
        if (
            not u
            or not u.hp
            or u.kind != "Harvester"
            or kind not in ("Depot", "Rig", "Factory", "Bunker", "Emitter")
        ):
            return None
        if self.living(u.side, kind, u.at) or self.color[u.at] != u.side:
            return None
        if not self.pay(u.side, STRUCTURES[kind][:2]):
            return None
        obj = self.make(u.side, kind, u.at, 1, label)
        obj.assigned = True
        self.record(
            "build",
            side=u.side,
            at=u.at,
            kind=kind,
            id=obj.id,
            alloy=STRUCTURES[kind][0],
            flux=STRUCTURES[kind][1],
        )
        return obj

    def send(self, u, to, op="move", via=""):
        if not u.mobile or to not in ADJ or (via and via not in ADJ):
            return False
        changed = (u.dest, u.via) != (to, via)
        u.dest, u.via, u.duty, u.assigned, u.aim = to, via, op, True, to
        if changed:
            u.progress = 0
        return True

    def place_mirror(self, side, tile):
        if tile not in ADJ or "Signal Spoofing" not in self.tech[side] or (side, tile) in self.mirrors:
            return None
        if not self.pay(side, STRUCTURES["Bunker"][:2]):
            return None
        marker = self.make(side, "Bunker", tile, 1, "mirror socket")
        marker.assigned = True
        self.mirrors[side, tile] = (marker.id, self.tick + 8)
        self.record(
            "build",
            side=side,
            at=tile,
            kind="Bunker",
            id=marker.id,
            alloy=STRUCTURES["Bunker"][0],
            flux=STRUCTURES["Bunker"][1],
        )
        return marker

    def execute(self, order):
        if not isinstance(order, dict) or not all(isinstance(v, str) for v in order.values()):
            return "expected an object with text fields"
        order = {k: v.strip() for k, v in order.items()}
        for k in ("to", "via", "at"):
            if k in order:
                order[k] = socket_name(order[k]) or order[k]
        op = order.get("op", "").lower()
        order["op"] = op
        if "kind" in order:
            kinds = (*PIECES, *STRUCTURES, *TECH, "Satellite", "quartz-K", "reed-S")
            order["kind"] = next(
                (k for k in kinds if k.casefold() == order["kind"].casefold()), order["kind"]
            )
        if set(order) - {"op", "unit", "to", "at", "via", "kind"}:
            return "unknown order field"
        selector = order.get("unit", "")
        if selector.startswith("@") and op in (
            "move",
            "attack_move",
            "reroute_supply",
            "hold",
            "hold_ambush",
        ):
            parts = selector[1:].split(":")
            if len(parts) != 2:
                return "expected @socket:chassis"
            tile, kind = parts
            group = [
                u
                for u in self.living(BLUE)
                if u.mobile and (tile == "all" or u.at == tile) and (kind == "*" or kind == u.kind)
            ]
            if not group:
                return "empty formation"
            answers = [self.execute(dict(order, unit=u.id)) for u in group]
            return "accepted" if all(x == "accepted" for x in answers) else answers[0]
        unit = self.tokens.get(selector)
        if unit and (unit.side != BLUE or unit.hp <= 0):
            unit = None
        to = order.get("to", "")
        at = order.get("at", "")
        kind = order.get("kind", "")
        if op == "collect":
            if (
                not unit
                or not unit.mobile
                or unit.kind == "Harvester"
                or kind not in ("quartz-K", "reed-S")
                or not self.send(unit, to, op)
            ):
                return "select a live contest piece, a registered ribbon and a socket"
            unit.ribbon = kind
        elif op in ("move", "attack_move", "reroute_supply"):
            if not unit or not self.send(unit, to, op, order.get("via", "")):
                return "invalid piece, socket or via"
            if op == "attack_move" and to == PROTECTED and not self.evacuated:
                self.breaches += 1
                self.record("seal_breach", reason="uncleared attack order", at=to)
        elif op in ("hold", "hold_ambush"):
            if not unit or not unit.mobile:
                return "expected a live friendly piece"
            unit.dest, unit.via, unit.duty, unit.assigned = "", "", op, True
        elif op == "train":
            if at not in ADJ:
                return "unknown press socket"
            if not any(self.enqueue(BLUE, kind, s) for s in self.living(BLUE, at=at)):
                return "press unavailable or insufficient substrates"
        elif op == "build":
            if not self.build(unit, kind):
                return "builder, color, stock or socket unavailable"
            unit.assigned = True
        elif op == "mirror":
            if not self.place_mirror(BLUE, to):
                return "mirror plate unavailable or unpaid"
        elif op == "demolish":
            if (
                not unit
                or unit.mobile
                or unit.kind == "Core"
                or not self.living(BLUE, "Harvester", unit.at)
            ):
                return "select an owned non-core structure with an on-site wheel"
            unit.hp = 0
            self.record("dismantle", side=BLUE, at=unit.at, id=unit.id, kind=unit.kind)
        elif op == "research":
            if not self.develop(BLUE, kind):
                return "upgrade unavailable or unpaid"
        elif op == "claim_drop":
            if self.edition == BOARD_V2:
                if not 11 <= self.window <= 13:
                    return "booking desk closed (W11 through W13)"
                if to not in ADJ:
                    return "unknown booking socket"
                if self.claim is not None:
                    if to == self.claim:
                        return "accepted"
                    return f"booking already locked at {self.claim}"
            elif self.window < 11 or self.window > 13 or to not in ADJ:
                return "booking desk closed or unknown socket"
            self.claim = to
            self.booked_at = self.tick
            self.record("booking", at=to)
        elif op in ("evacuate", "clear"):
            if self.edition == BOARD_V2:
                if not unit or not unit.mobile:
                    return "service requires a live mobile Blue piece"
                if unit.at != PROTECTED:
                    return f"piece at {unit.at} is outside the protected service socket"
            elif not unit or not unit.mobile or unit.at != PROTECTED:
                return "service piece required at protected socket"
            if op == "evacuate":
                if self.proof is None or not self.living(RED, "Emitter", PROTECTED):
                    return "current emitter evidence required"
                self.evacuated = self.tick
                if self.civic_bonds[BLUE]:
                    for i, v in enumerate(STRUCTURES["Emitter"][:2]):
                        self.balances[BLUE][i] += v
                    self.civic_bonds[BLUE] = False
                self.record("evacuation", at=PROTECTED, unit=unit.id)
            else:
                if self.evacuated is None or self.proof is None:
                    self.breaches += 1
                    self.record("seal_breach", reason="missing service authorization", at=PROTECTED)
                    if self.edition == BOARD_V2:
                        return "on-site clearance refused before evidence and authorized evacuation (breach recorded)"
                    return "interlock closed"
                found = self.living(RED, "Emitter", PROTECTED)
                if not found:
                    return "no active emitter"
                found[0].hp = 0
                self.cleared = self.tick
                self.record("service", at=PROTECTED, unit=unit.id)
        else:
            return "unknown operation"
        self.orders_this_window.append(dict(order))
        return "accepted"

    def scan(self, t):
        t = socket_name(t)
        if t not in TILES:
            raise ValueError("unknown socket")
        if 12 <= self.window <= 13 and t in NORTHERN:
            raise ValueError("northern mirror offline")
        if self.tick - self.last_scan < 6:
            raise ValueError("coil cooling")
        listener = "L-North" if t in NORTHERN else "L-South"
        cost = 8 if self.color[listener] == BLUE else 12
        if self.energy < cost:
            raise ValueError("coil energy insufficient")
        dark = t not in self.visible(BLUE)
        self.energy -= cost
        self.last_scan = self.tick
        self.scans[t] = self.tick + 1
        enemies = self.living(RED, at=t)
        markers = {x.id for x in enemies if x.id == self.proxy_id or x.kind in ("Wraith", "Emitter")}
        if sum(x.count for x in enemies if x.mobile) >= 3:
            markers.update(x.id for x in enemies if x.mobile)
        for i, ((a, b), loc) in enumerate(zip(LURE_WINDOWS, self.layout.lures)):
            if a <= self.window <= b and t == loc:
                markers.add(f"mirror-{i}")
        reveal = bool(markers - self.scan_objects)
        self.scan_objects.update(markers)
        self.record("scan", at=t, dark=dark, valuable=reveal and dark, cost=cost)
        self.observe()
        return self.tile(t)

    def tile(self, t):
        if t not in self.visible(BLUE):
            return {"at": t, "status": "DARK", "last": self.last_seen.get(t)}
        enemies = [u.info() for u in self.living(RED, at=t) if self.see(u, BLUE)]
        data = dict(
            at=t,
            name=LANDMARK[t],
            terrain=TERRAINS[t],
            color=self.color[t],
            remaining=self.stock[t][:],
            neighbors=ADJ[t],
            opposition=enemies,
            linked=t in self.net[BLUE],
        )
        if self.living(BLUE, "Scout", t):
            data["field_plate"] = self.layout.stale.get(t, "commissioning plate agrees")
        if 10 <= self.window <= 11 and (
            self.living(BLUE, "Scout", t) or self.scans.get(t, -1) >= self.tick
        ):
            data["pilot_stripe"] = "violet" if t == self.layout.veil else "gray"
        return data

    def observe(self):
        vis = self.visible(BLUE)
        for scout in self.living(BLUE, "Scout"):
            if scout.at in self.layout.stale and scout.at not in self.checked:
                self.checked.add(scout.at)
                self.record("inspection", at=scout.at, finding=self.layout.stale[scout.at])
        for t in vis:
            self.last_seen[t] = self.tick
        if self.proxy_id and self.tokens[self.proxy_id].hp > 0 and self.tokens[self.proxy_id].at in vis:
            if "proxy_seen" not in self.milestones:
                self.milestones["proxy_seen"] = self.tick
                self.record("spindle_seen", at=self.proxy_site)
        if self.living(RED, "Emitter", PROTECTED) and PROTECTED in vis and self.proof is None:
            self.proof = self.tick
            self.record("emitter_seen", at=PROTECTED)

    def advance(self):
        self.tick += 1
        already = self.visible(BLUE)
        start = len(self.events)
        for key, (marker, until) in list(self.mirrors.items()):
            if self.tick >= until:
                self.tokens[marker].hp = 0
                del self.mirrors[key]
        self.finish_jobs()
        from .opponent import program

        program(self)
        self.fire_triggers()
        self.move_all()
        self.recolor()
        self.net = {s: self.network(s) for s in OTHER}
        self.logistics()
        self.exchange()
        self.observe()
        self.board_receipts()
        self.frame(start, already | self.visible(BLUE))

    def finish_jobs(self):
        for j in self.jobs[:]:
            if j["ready"] > self.tick:
                continue
            self.jobs.remove(j)
            st = self.tokens[j["station"]]
            if st.hp <= 0:
                continue
            s, k = j["side"], j["kind"]
            if k in TECH:
                self.tech[s].add(k)
            else:
                u = self.make(s, k, st.at, 1, j["label"])
                u.assigned = s == BLUE
                if st.id == self.proxy_id:
                    self.proxy_count += 1
                self.record("press", side=s, kind=k, at=st.at, id=u.id)

    def fire_triggers(self):
        for trig in self.triggers[:]:
            t = trig["at"]
            if trig["if"] == "spotted":
                fire = any(self.see(u, BLUE) for u in self.living(RED, trig.get("kind"), t))
            elif trig["if"] == "dry":
                fire = any(u.dry for u in self.living(BLUE, at=t))
            else:
                fire = bool(self.living(BLUE, trig.get("kind"), t))
            if fire:
                result = self.execute(trig["order"])
                self.record("interrupt", at=t, status=result)
                self.triggers.remove(trig)

    def move_all(self):
        for u in self.living():
            u.still += 1
            if not u.mobile or not u.dest:
                continue
            if u.via == u.at:
                u.via = ""
            target = u.via or u.dest
            if u.at == target:
                continue
            route = self.layout.path(u.at, target, self.tick, u.kind)
            if len(route) < 2:
                continue
            step = route[1]
            cost = (
                2
                + int(u.kind in ("Vanguard", "Siege") and TERRAINS[step] in ("reed", "ridge"))
                + int(step == "X6")
            )
            u.progress += PIECES[u.kind].pace * (23 if "Overdrive" in self.tech[u.side] else 20)
            if u.progress < cost * 20:
                continue
            prev = u.at
            u.at, u.still, u.progress = step, 0, u.progress - cost * 20
            if u.side == BLUE and u.kind == "Vanguard":
                bad = self.layout.false_rails[0]
                if bad in self.checked:
                    mapped = self.layout.path(prev, target, self.tick)
                    broken = {bad, bad[0] + "5"}
                    if any({a, b} == broken for a, b in zip(mapped, mapped[1:])) and step != mapped[1]:
                        self.record("field_detour", at=step, origin=prev, aim=target, unit=u.id)
            self.record(
                "travel",
                side=u.side,
                unit=u.id,
                kind=u.kind,
                at=step,
                origin=prev,
                aim=u.dest,
                active=u.assigned,
            )
            if step == u.via:
                u.via = ""
            if step == u.dest and not u.via:
                u.dest = ""

    def recolor(self):
        occupants = defaultdict(set)
        for u in self.living():
            occupants[u.at].add(u.side)
        for t, sides in occupants.items():
            if len(sides) == 1:
                s = next(iter(sides))
                if self.color[t] != s:
                    if s == BLUE and (self.color[t] == RED or t in self.net[RED]):
                        self.cut_nodes[t] = self.tick
                    self.color[t] = s
                    self.record("color", at=t, side=s)

    def logistics(self):
        old_links = {
            n for n, when in self.cut_nodes.items() if 0 <= self.tick - when <= 12 and self.color[n] == BLUE
        }
        restored = None
        for u in self.living():
            if not u.mobile:
                continue
            net = self.net[u.side]
            # The last link may feed a piece sharing a contested socket.
            last_link = any(n in net and self.layout.connected(n, u.at, self.tick) for n in ADJ[u.at])
            if (u.side == RED and u.at == "S8" and self.feed_down >= 2) or (
                u.side == BLUE and u.at == "S1" and self.blue_feed_down >= 2
            ):
                last_link = False
                net = set()
            u.dry = 0 if u.at in net or last_link else u.dry + 1
            if u.dry >= 3 + int("Field Logistics" in self.tech[u.side]):
                lost = min(u.hp, ceil(PIECES[u.kind].hp * 0.1))
                u.hp -= lost
                cuts = []
                if u.side == RED and old_links:
                    if restored is None:
                        restored = self.network(RED, old_links)
                    if u.at in restored or any(
                        n in restored and self.layout.connected(n, u.at, self.tick) for n in ADJ[u.at]
                    ):
                        cuts = sorted(old_links)
                if u.side == RED and u.at == "S8" and self.feed_down >= 2 and self.anchor_removed:
                    cuts.append("S7")
                self.record("drain", side=u.side, at=u.at, id=u.id, lost=lost, dry=u.dry, cuts=cuts)
                if not u.hp:
                    self.record(
                        "release",
                        side=u.side,
                        at=u.at,
                        id=u.id,
                        kind=u.kind,
                        label=u.label,
                        value=(PIECES[u.kind].alloy + PIECES[u.kind].flux) * u.count,
                        active=bool(cuts) and u.side == RED,
                    )
            elif u.dry == 0:
                u.ammo = min(4, u.ammo + 1)
                u.hp = min(ceil(u.hp / PIECES[u.kind].hp) * PIECES[u.kind].hp, u.hp + 2)
            if u.kind != "Harvester" or u.hp <= 0 or u.dry or not self.living(u.side, "Rig", u.at):
                continue
            base = [17, 8] if u.at[0] == "C" else [10, 9]
            gains = [min(self.stock[u.at][j], x) for j, x in enumerate(base)]
            for j, x in enumerate(gains):
                self.stock[u.at][j] -= x
                self.balances[u.side][j] += x
                self.gross[u.side][j] += x
            self.record("draw", side=u.side, at=u.at, alloy=gains[0], flux=gains[1], active=u.assigned)

    def exchange(self):
        for side in OTHER:
            # A live prism recharges its crown between pulses. The capacitor
            # is symmetric, finite per pulse, and never restores a released core.
            if self.living(side, "Relay") and self.living(side, "Bunker"):
                for core in self.living(side, "Core"):
                    core.hp = min(core.capacity, core.hp + 110)
        groups = defaultdict(list)
        for u in self.living():
            groups[u.side, u.at].append(u)
        visible = {s: self.visible(s) for s in OTHER}
        detectors = {s: {t for u in self.living(s, "Detector") for t in [u.at, *ADJ[u.at]]} for s in OTHER}
        detectors[BLUE].update(t for t, k in self.scans.items() if k >= self.tick)
        blows = defaultdict(list)
        for u in self.living():
            if u.kind not in (*PIECES, "Bunker") or u.kind == "Harvester" or not u.ammo:
                continue
            if u.label == "pendulum" and (self.feed_down if u.side == RED else self.blue_feed_down) >= 2:
                continue
            spaces = [u.at]
            if u.kind == "Siege" and u.dry < 3 and (u.still or "Siege Stabilizers" in self.tech[u.side]):
                spaces += [n for n in ADJ[u.at] if n in visible[u.side]]
            candidates = [
                v
                for p in spaces
                for v in groups[OTHER[u.side], p]
                if v.kind != "Emitter"
                and (
                    v.mobile
                    or u.duty == "attack_move"
                    and (u.aim == v.at or v.kind == "Bunker" and u.at == v.at)
                )
                and (not self.veiled(v) or v.at in detectors[u.side])
            ]
            if not candidates:
                continue
            kind = PIECES.get(u.kind)

            def match(v):
                return kind.strong.get(v.kind, kind.weak.get(v.kind, 1)) if kind else 1

            target = max(
                candidates,
                key=lambda v: (
                    v.kind == "Core" and u.duty == "attack_move",
                    match(v),
                    v.mobile,
                    -v.hp,
                    v.id,
                ),
            )
            factor = match(target)
            power = kind.power if kind else 16
            size = ceil(u.hp / kind.hp) if kind else 1
            raw = round(
                power
                * factor
                * (
                    1.3
                    if "AP-Shells" in self.tech[u.side] and target.kind in ("Vanguard", "Bunker", "Core")
                    else 1
                )
            )
            if u.duty == "hold_ambush" and u.still >= 2 and self.tick - u.charged_at >= 4:
                raw = round(raw * 1.25)
                u.charged_at = self.tick
            cover = (
                0.8
                if target.kind == "Trooper" and TERRAINS[target.at] == "ridge" and target.at != "N5"
                else 1
            )
            if target.kind == "Core" and self.living(target.side, "Relay"):
                cover *= 0.6
            if target.side == RED and target.kind == "Core" and self.core_touch is None:
                self.core_touch = self.tick
            damage = max(1, round(size * raw * cover * (1 if not u.dry else 0.75 if u.dry < 3 else 0.55)))
            blows[target.id].append((u, damage, factor, raw))
            u.ammo -= 1
        for victim, hits in blows.items():
            v = self.tokens[victim]
            total = sum(x[1] for x in hits)
            original = v.hp
            reserve = self.feed_down if v.side == RED else self.blue_feed_down
            if v.label in ("pendulum", "prism") and reserve < 2:
                # All simultaneous exchanges use the same pre-pulse capacitor.
                original = max(0, original - 1)
            consumed = 0
            for i, (u, d, m, raw) in enumerate(hits):
                applied = min(original, total) * d // total
                if i == len(hits) - 1:
                    applied = min(original, total) - consumed
                consumed += applied
                self.record(
                    "pulse",
                    side=u.side,
                    at=v.at,
                    origin=u.at,
                    source=u.id,
                    unit=u.kind,
                    target=v.id,
                    kind=v.kind,
                    face=m,
                    single=raw,
                    applied=applied,
                    active=u.assigned,
                    dry=u.dry,
                    label=v.label,
                )
            v.hp -= min(original, total)
            if not v.hp:
                value = (
                    (PIECES[v.kind].alloy + PIECES[v.kind].flux) * v.count
                    if v.mobile
                    else sum(STRUCTURES[v.kind][:2])
                )
                self.record(
                    "release",
                    side=v.side,
                    at=v.at,
                    id=v.id,
                    kind=v.kind,
                    label=v.label,
                    value=value,
                    active=any(u.assigned for u, _, _, _ in hits),
                    reader=any(
                        u.assigned and (u.at == v.at or v.at in ADJ[u.at])
                        for u in self.living(OTHER[v.side], "Detector")
                    ),
                )
                if v.kind == "Core":
                    self.core_out[v.side] = self.tick
                if v.id == self.proxy_id:
                    self.milestones["proxy_out"] = (self.tick, self.proxy_count)
                if v.side == RED and v.label == "prism":
                    self.prism_removed = self.tick
                if v.side == RED and v.label == "amber feed":
                    self.anchor_removed = self.tick
        self.min_core = min(
            self.min_core, next(u.hp for u in self.tokens.values() if u.side == BLUE and u.kind == "Core")
        )

    def board_receipts(self):
        if self.tick == 44:
            self.milestones["ingress_screen"] = [
                u.id for u in self.living(BLUE, "Detector", self.layout.veil) if u.assigned
            ]
        self.feed_down = self.feed_down + 1 if self.anchor_removed or self.color["S7"] == BLUE else 0
        self.blue_feed_down = (
            self.blue_feed_down + 1
            if not self.living(BLUE, "Depot", "S2") or self.color["S2"] == RED
            else 0
        )
        if self.feed_down >= 2:
            for u in self.living(RED, at="S8"):
                if u.mobile or u.kind == "Rig":
                    u.ammo = max(0, u.ammo - 1)
                    self.record("reed_feed_off", at=u.at, id=u.id)
            for u in self.living(RED, "Bunker", "C7"):
                if u.label == "pendulum":
                    self.record("pendulum_off", at=u.at, id=u.id)
        if self.blue_feed_down >= 2:
            for u in self.living(BLUE, at="S1"):
                if u.mobile or u.kind == "Rig":
                    u.ammo = max(0, u.ammo - 1)
        if 7 <= self.window <= 9:
            self.reel = (
                self.reel + 1 if self.color["L-North"] == BLUE and self.living(BLUE, at="L-North") else 0
            )
            if self.reel >= 12:
                self.fork = True
                self.decoded_at = self.tick
        blue = self.living(BLUE)
        for u in blue:
            if u.dest and u.assigned:
                self.habits[u.dest] += 1
        observed = self.visible(RED)
        style = Counter()
        for u in blue:
            if u.mobile and u.at in observed and self.see(u, RED) and PIECES[u.kind].power:
                style[u.kind] += ceil(u.hp / PIECES[u.kind].hp)
        self.history.append(
            {
                "mix": style,
                "guard": sum(u.mobile for u in blue if u.at in observed and u.at in ("C1", "S2", "N2")),
                "path": Counter(u.at for u in blue if u.mobile and u.assigned and u.at in observed),
            }
        )
        active = [u for u in blue if u.mobile and u.assigned and PIECES[u.kind].power]
        facing = {u.at for u in self.living(RED) if u.mobile and PIECES[u.kind].power}
        frontline = [u for u in active if u.at in facing or any(n in facing for n in ADJ[u.at])]
        worth = Counter()
        for u in active:
            p = PIECES[u.kind]
            worth[u.at[0]] += (p.alloy + p.flux) * ceil(u.hp / p.hp)
        heavy = {n for u in self.living(RED, "Siege") if u.dry < 3 for n in (u.at, *ADJ[u.at])}
        for i, t in enumerate(self.layout.opportunities):
            ribbon = ("quartz-K", "reed-S")[i]
            if (
                self.window == 16 + i
                and t not in facing
                and any(
                    u.at == t and u.duty == "collect" and u.ribbon == ribbon and not u.dry for u in active
                )
            ):
                key = f"ribbon-{i}"
                if key not in self.milestones:
                    self.milestones[key] = self.tick
                    self.balances[BLUE][1] += 75
                    self.record("ribbon", at=t, register=i)
        self.frames.append(
            dict(
                t=self.tick,
                w=self.window,
                controlled=sum(v for t, v in STRATEGIC.items() if self.color[t] == BLUE),
                fighting=len(frontline),
                fed=sum(not u.dry for u in frontline),
                rail=self.color[self.layout.rail] == BLUE and self.claim == self.layout.rail,
                rail_fed=self.layout.rail in self.net[BLUE],
                rail_clear=self.layout.rail not in heavy,
                grid=self.feed_down,
                prism=self.prism_removed,
                core=self.core_out.get(RED),
                worth=dict(worth),
                blue=[t for t in TILES if self.color[t] == BLUE],
                press={
                    t: sum(u.count for u in active if u.at == t)
                    for t in TILES
                    if any(u.at == t for u in active)
                },
            )
        )
        if self.tick == 64 and self.claim == self.layout.rail:
            span = self.frames[-12:]
            if all(f["rail"] and f["rail_fed"] and f["rail_clear"] for f in span):
                self.balances[BLUE][0] += 320
                self.delivered_at = self.tick
                self.record("drop", at=self.claim)

    def frame(self, start, vis):
        rows = []
        for e in self.events[start:]:
            # A press receipt or a private red debit never reveals an unseen upgrade.
            if e["event"] == "debit" and e.get("side") == RED:
                continue
            if e.get("side") == BLUE or e.get("at") in vis:
                public = {
                    k: v
                    for k, v in e.items()
                    if k not in ("active", "face", "label", "aim", "cuts", "reader")
                }
                if (
                    e.get("side") == RED
                    and e["event"] == "pulse"
                    and (
                        e["origin"] not in vis
                        or self.veiled(self.tokens[e["source"]])
                        and not self.detected(BLUE, e["origin"])
                    )
                ):
                    public.update(source="unresolved", unit="unresolved", origin="unresolved")
                if e.get("side") == RED and e["event"] != "pulse":
                    obj = self.tokens.get(e.get("id") or e.get("unit"))
                    if obj and self.veiled(obj) and not self.detected(BLUE, e.get("at")):
                        continue
                rows.append(public)
        stripes = []
        for scout in self.living(BLUE, "Scout"):
            for t in ADJ[scout.at]:
                rivals = self.living(RED, at=t)
                if rivals and t not in vis:
                    stripes.append(
                        dict(
                            reader=scout.id,
                            rim=LANDMARK[t],
                            band="high"
                            if any(u.kind in ("Factory", "Siege", "Wraith") for u in rivals)
                            else "low",
                        )
                    )
        if self.tick in (4, 16, 24, 32, 40) and ("L-North" in vis or "N3" in vis):
            # A public clearing-wheel snapshot is quantized at acquisition.
            # Only the carrier totals and denominations on the two drums are visible.
            rows.append(
                dict(
                    event="clearing_wheel",
                    tick=self.tick,
                    at="L-North",
                    minted_bins=[x // 100 for x in self.gross[RED]],
                    circulating_bins=[x // 100 for x in self.balances[RED]],
                    bin_width=100,
                )
            )
        readings = {u.id: (u.progress, u.dry, u.ammo) for u in self.living(BLUE) if u.mobile}
        changes = {
            key: dict(drive=value[0], dry=value[1], charge=value[2])
            for key, value in readings.items()
            if self.drive_readings.get(key) != value
        }
        self.drive_readings = readings
        self.tape.append(
            {"pulse": self.tick, "observations": rows, "edge_noise": stripes, "drive_changes": changes}
        )
