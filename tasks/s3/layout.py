"""Placement, ports, finite inventories and transactional construction."""

from collections import Counter
from dataclasses import dataclass, field
import re

from .rules import (BLOCKS, CORE, FLUIDS, GENERATORS, ITEMS, MAX_AMMO_ITEM, NODE_REACH,
                    ORIGINS, PRIORITIES, RECIPES, ROUTES, SCALE, TURRETS, adjacent,
                    footprint, room)


class RuleError(ValueError):
    """A public gameplay rejection with a repairable cause."""


def check(ok, message):
    if not ok:
        raise RuleError(message)


def qty(stock, material):
    return sum(stock.get(material, {}).values())


def put(stock, material, amounts):
    if amounts:
        saved = stock.setdefault(material, {})
        for source, amount in amounts.items():
            if amount:
                saved[source] = saved.get(source, 0) + amount


def take(stock, material, amount):
    taken = {}
    known = stock.get(material, {})
    for source in ORIGINS:
        number = min(amount, known.get(source, 0))
        if number:
            known[source] -= number
            amount -= number
            taken[source] = number
    return taken


def pair(v):
    check(isinstance(v, (list, tuple)) and len(v) == 2
          and all(type(c) is int for c in v) and room(*v),
          f"Expected an in-bounds [x,y] cell, got {v!r}")
    return tuple(v)


def name(value):
    check(isinstance(value, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,31}", value),
          f"Invalid id {value!r}; use 1-32 ASCII letters, digits, _ or - and start with a letter")
    return value


def line_cells(waypoints):
    points = list(map(pair, waypoints))
    if not points:
        return []
    path = [points[0]]
    for x, y in points[1:]:
        a, b = path[-1]
        check((a == x) != (b == y), f"Use nonrepeated orthogonal waypoints at {[a,b]} and {[x,y]}")
        dx, dy = (x > a) - (x < a), (y > b) - (y < b)
        while (a, b) != (x, y):
            a, b = a + dx, b + dy
            path.append((a, b))
    check(len(set(path)) == len(path), "A route cannot cross itself")
    return path


def distance(left, right):
    return min(abs(x - a) + abs(y - b) for x, y in left for a, b in right)


def range_sq(left, right):
    return min((x-a)**2+(y-b)**2 for x,y in left for a,b in right)


@dataclass
class Block:
    id: str
    kind: str
    xy: tuple
    hp: int
    stock: dict = field(default_factory=dict)
    ore: str | None = None
    grid: str | None = None
    enabled: bool = True
    ammo: str | None = None
    priority: str = "FIRST"
    energy: int = 0
    warmup: int = 0
    magazines: dict = field(default_factory=dict)
    overdrive: int = 0

    @property
    def spec(self):
        return CORE if self.kind == "CORE" else BLOCKS[self.kind]

    @property
    def cells(self):
        return footprint(*self.xy, self.spec.size)


@dataclass
class Route:
    id: str
    kind: str
    material: str
    source: str
    target: str
    source_at: tuple
    target_at: tuple
    cells: tuple
    priority: int = 1
    broken: set = field(default_factory=set)
    in_transit: list = field(default_factory=list)
    shared: bool = False
    last_sent: int = -1
    last_delivered: int = -1

    @property
    def rate(self):
        return ROUTES[self.kind][0]

    @property
    def delay(self):
        return max(1, (len(self.cells) + 3) // 4)


@dataclass
class Costs:
    bp: int = 0
    built: Counter = field(default_factory=Counter)
    demolished: Counter = field(default_factory=Counter)
    spent: Counter = field(default_factory=Counter)
    discarded: Counter = field(default_factory=Counter)

    def record(self):
        return {"bp": self.bp, **{k:dict(getattr(self,k)) for k in ("built","demolished","spent","discarded")}}

    def include(self, other):
        self.bp += other.bp
        self.built.update(other.built)
        self.demolished.update(other.demolished)
        self.spent.update(other.spent)
        self.discarded.update(other.discarded)


def accepted(block, material):
    kind, role = block.kind, block.spec.family
    if role in ("core", "junction", "stock"):
        return material in (ITEMS if role == "core" else ITEMS + FLUIDS)
    if role == "mine":
        return material == "water"
    if kind in TURRETS:
        return material == "cryofluid" or material in TURRETS[kind].ammo
    if kind in RECIPES:
        return material in RECIPES[kind][0]
    if kind in GENERATORS:
        return material in GENERATORS[kind][1]
    return False


def capacity(block, material):
    current = qty(block.stock, material)
    role = block.spec.family
    if role == "core":
        return 999_999 * SCALE - current
    if role == "stock":
        return max(0, 300 * SCALE - sum(qty(block.stock, key) for key in block.stock))
    if role == "junction":
        return max(0, 32 * SCALE - sum(qty(block.stock, key) for key in block.stock))
    if role == "tower":
        return MAX_AMMO_ITEM - current
    return (120 if material in FLUIDS else 34) * SCALE - current


class Layout:
    def __init__(self, case):
        self.terrain = case.terrain()
        self.deposits = {o.id: o for o in case.deposits()}
        self.ore_at = {cell:o.id for o in self.deposits.values() for cell in o.cells}
        self.blocks = {"core": Block("core", "CORE", case.core, CORE.hp * SCALE)}
        self.routes = {}
        self.occupied = {p:"core" for p in self.blocks["core"].cells}
        self.route_at = {}
        self.links = set()
        self.open_breakers = set()

    def get(self, identity):
        check(isinstance(identity, str) and identity in self.blocks, f"No live building {identity!r}")
        return self.blocks[identity]

    def route(self, identity):
        check(isinstance(identity, str) and identity in self.routes, f"No route {identity!r}")
        return self.routes[identity]

    def put_build(self, action, costs, wave):
        identity = name(action["id"])
        kind = action["kind"]
        check(identity not in self.blocks and identity not in self.routes, f"Id {identity} is already in use")
        check(kind in BLOCKS, f"Unknown buildable type {kind!r}")
        spec = BLOCKS[kind]
        xy = pair(action["at"])
        structure = Block(identity, kind, xy, spec.hp * SCALE)
        for p in structure.cells:
            check(room(*p), f"{identity} footprint exits the map at {p}")
            check(not self.terrain.get(p), f"{identity} footprint crosses terrain at {p}")
            check(p not in self.occupied, f"{identity} footprint is blocked by a building at {p}")
            if p in self.route_at:
                lanes=[self.routes[k] for k in self.route_at[p]]
                check(kind=="ROUTER_JUNC" and all(lane.kind!="FLUID_PIPE" and self.axis(lane.cells,p)
                                                  for lane in lanes),
                      f"{identity} footprint is blocked by a line at {p}")
        ores = {self.ore_at[p] for p in structure.cells if p in self.ore_at
                and self.deposits[self.ore_at[p]].available_wave <= wave}
        if spec.family == "mine":
            check(len(ores)==1 and set(structure.cells)==set(self.deposits[next(iter(ores))].cells),
                  f"{identity} must cover the full 2×2 footprint of one surveyed deposit")
            structure.ore = next(iter(ores))
            check(self.deposits[structure.ore].material != "titanium" or kind=="PNEU_DRILL",
                  "Titanium requires a pneumatic drill")
        if spec.family == "pump":
            check(any(ground=="water" and adjacent(p,structure.cells) for p,ground in self.terrain.items()),
                  f"{identity} must share a side with a water tile")
        if kind in TURRETS:
            structure.ammo = next(iter(TURRETS[kind].ammo))
        self.configure(structure, action)
        self.spend(spec.cost, costs)
        costs.bp += spec.bp
        self.blocks[identity] = structure
        self.occupied.update((cell, identity) for cell in structure.cells)

    @staticmethod
    def configure(structure, action):
        if "ammo" in action:
            check(structure.kind in TURRETS and action["ammo"] in TURRETS[structure.kind].ammo,
                  f"{structure.id} cannot fire with {action['ammo']!r}")
            structure.ammo = action["ammo"]
        if "priority" in action:
            check(structure.kind in TURRETS and action["priority"] in PRIORITIES,
                  f"{structure.id} cannot use that targeting priority")
            structure.priority = action["priority"]
        if "enabled" in action:
            structure.enabled = action["enabled"]

    def spend(self, bill, costs):
        bank = self.blocks["core"].stock
        for item, count in bill.items():
            check(qty(bank, item) >= count * SCALE,
                  f"Core needs {count} {item} and has {qty(bank,item)/SCALE:g}; use a smaller batch or replenish it")
        for item, count in bill.items():
            amounts = take(bank, item, count * SCALE)
            for origin, amount in amounts.items():
                costs.spent[f"{item}:{origin}"] += amount
        costs.built.update(bill)

    def lay(self, action, costs):
        ident = name(action["id"])
        check(ident not in self.blocks and ident not in self.routes, f"Id {ident} is already in use")
        kind = action["kind"]
        material = action["material"]
        check(kind in ROUTES and material in ITEMS + FLUIDS, "Unknown route kind or material")
        check((kind=="FLUID_PIPE") == (material in FLUIDS), "Pipes carry water or cryofluid. Belts carry solid items.")
        source, target = self.get(action["source"]), self.get(action["target"])
        check(source.id != target.id, "A route needs distinct endpoint buildings")
        check(accepted(target, material), f"{target.id} does not receive {material}")
        check(not any(r.source==source.id and r.target==target.id and r.material==material
                      for r in self.routes.values()), "A directed endpoint pair already carries that material")
        cells = line_cells(action["waypoints"])
        shared=action.get("shared",False)
        if cells:
            check(adjacent(cells[0],source.cells), f"First route tile {cells[0]} must touch {source.id} along an edge")
            check(adjacent(cells[-1],target.cells), f"Last route tile {cells[-1]} must touch {target.id} along an edge")
        else:
            check(distance(source.cells,target.cells)==1, "Empty waypoints require adjacent endpoint buildings")
        for index, cell in enumerate(cells):
            self.check_route_cell(cell, kind, cells, index, ident, shared, material)
        charged=sum(not self.has_hull(p,kind) for p in cells) if cells else 1
        bill = {item:amount*charged for item,amount in ROUTES[kind][1].items() if charged}
        self.spend(bill, costs)
        costs.bp += max(1,len(cells))
        lane = Route(ident, kind, material, source.id, target.id, source.xy, target.xy, tuple(cells), action.get("priority",1), shared=shared)
        self.routes[ident] = lane
        for cell in cells:
            self.route_at.setdefault(cell, set()).add(ident)

    def same_belt(self,cell,kind):
        active=self.route_at.get(cell,set())
        return bool(active) and all(self.routes[r].kind==kind for r in active)

    def has_hull(self,cell,kind):
        return any(self.routes[r].kind==kind for r in self.route_at.get(cell,()))

    def check_route_cell(self,cell,kind,cells,index,ident,shared=False,material=None):
        check(not self.terrain.get(cell), f"Route {ident} meets terrain at {cell}")
        building = self.occupied.get(cell)
        if not building or (self.blocks[building].kind=="ROUTER_JUNC" and shared):
            others=self.route_at.get(cell,set())-{ident}
            if kind=="FLUID_PIPE":
                check(not others or all(self.routes[r].material==material for r in others),
                      f"Water and cryofluid need separate pipes at {cell}")
            check(not others or (shared and self.same_belt(cell,kind)),
                  f"Route {ident} is blocked by a live line at {cell}")
            return
        check(self.blocks[building].kind=="ROUTER_JUNC" and kind!="FLUID_PIPE" and 0<index<len(cells)-1,
              f"Route {ident} is blocked by {building} at {cell}")
        axis=self.axis(cells,cell)
        check(axis is not None,f"A junction crossing at {cell} must be straight")
        for other in self.route_at.get(cell,set())-{ident}:
            crossed = self.routes[other].cells
            check(axis != self.axis(crossed,cell), f"Junction path is occupied at {cell}")

    @staticmethod
    def axis(path,cell):
        index=path.index(cell)
        if not 0<index<len(path)-1:
            return None
        a,p,b=path[index-1:index+2]
        if a[1]==p[1]==b[1]:
            return "H"
        if a[0]==p[0]==b[0]:
            return "V"
        return None

    def fix_route(self, ident, costs):
        lane = self.route(ident)
        source,target=self.get(lane.source),self.get(lane.target)
        check(source.xy==lane.source_at and target.xy==lane.target_at,
              f"Restore the original ports for {ident} or dismantle it and lay a new route")
        for cell in sorted(lane.broken):
            self.check_route_cell(cell,lane.kind,lane.cells,lane.cells.index(cell),ident,lane.shared,lane.material)
        count=len(lane.broken)
        check(count>0, f"Route {ident} has no missing tiles")
        charged=sum(not self.has_hull(p,lane.kind) for p in lane.broken)
        self.spend({m:n*charged for m,n in ROUTES[lane.kind][1].items() if charged},costs)
        costs.bp += count
        for cell in lane.broken:
            self.route_at.setdefault(cell,set()).add(ident)
        lane.broken.clear()

    def refund(self, bill, costs):
        costs.demolished.update(bill)
        for material, amount in bill.items():
            put(self.blocks["core"].stock, material, {"initial": amount * SCALE // 2})

    def remove_route(self, ident):
        lane = self.routes.pop(ident)
        for cell in lane.cells:
            active = self.route_at.get(cell)
            if active:
                active.discard(ident)
                if not active:
                    del self.route_at[cell]
        return lane

    def remove_block(self, ident):
        b = self.blocks.pop(ident)
        for cell in b.cells:
            del self.occupied[cell]
        self.links = {edge for edge in self.links if ident not in edge}
        return b

    @staticmethod
    def loss_stocks(cargo, lost):
        for material in cargo:
            for origin, amount in cargo[material].items():
                lost[f"{material}:{origin}"] += amount

    @staticmethod
    def loss_transit(lane, lost):
        for _, cargo in lane.in_transit:
            for origin, amount in cargo.items():
                lost[f"{lane.material}:{origin}"] += amount
        lane.in_transit.clear()

    def deconstruct(self, ident, costs):
        check(ident != "core", "The core cannot be dismantled")
        if ident in self.routes:
            lane = self.remove_route(ident)
            intact = (sum(p not in lane.broken and not self.has_hull(p,lane.kind) for p in lane.cells)
                      if lane.cells else 1)
            self.refund({m:n*intact for m,n in ROUTES[lane.kind][1].items()},costs)
            costs.bp += 2
            self.loss_transit(lane, costs.discarded)
            return
        b = self.get(ident)
        check(not any(ident in (r.source,r.target) for r in self.routes.values()),
              f"Dismantle the routes attached to {ident} in the same batch first")
        check(not any(p in self.route_at for p in b.cells), f"Dismantle crossings on {ident} before removing it")
        self.remove_block(ident)
        self.refund(b.spec.cost,costs)
        costs.bp += 2
        self.loss_stocks(b.stock, costs.discarded)

    def wire(self, entry, costs):
        n = self.get(entry["node_id"])
        check(n.kind=="POWER_NODE", f"{n.id} is not a power node")
        circuit = name(entry["grid_id"])
        disconnect = entry.get("disconnect",False)
        check(n.grid in (None,circuit), f"{n.id} belongs to {n.grid}; disconnect it first")
        if not disconnect:
            n.grid = circuit
        for ident in entry["targets"]:
            b = self.get(ident)
            check(b.id!=n.id and (b.spec.power or b.spec.family in ("generator","node","battery")),
                  f"{b.id} is not an eligible power endpoint")
            key=tuple(sorted((n.id,b.id)))
            if disconnect:
                self.links.discard(key)
                for p in (n,b):
                    if not any(p.id in edge for edge in self.links):
                        p.grid=None
                continue
            check(b.grid in (None,circuit), f"{b.id} belongs to {b.grid}; disconnect it first")
            check(range_sq(n.cells,b.cells) <= NODE_REACH**2, f"{b.id} is beyond node range {NODE_REACH} of {n.id}")
            if key not in self.links:
                costs.bp += 1
                self.links.add(key)
                b.grid=circuit

    def components(self):
        neighbors = {b.id:[] for b in self.blocks.values()
                     if b.spec.power or b.spec.family in ("generator","node","battery")}
        for a,b in sorted(self.links):
            neighbors[a].append(b)
            neighbors[b].append(a)
        unseen = set(neighbors)
        groups = []
        for first in neighbors:
            if first not in unseen:
                continue
            pile=[first]
            unseen.remove(first)
            group=[]
            while pile:
                node=pile.pop()
                group.append(self.blocks[node])
                for next_id in neighbors[node]:
                    if next_id in unseen:
                        unseen.remove(next_id)
                        pile.append(next_id)
            groups.append(tuple(sorted(group,key=lambda b:b.id)))
        return groups
