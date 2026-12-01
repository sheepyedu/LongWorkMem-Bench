"""Meridian Strait board and piece physics. One tick is fifteen virtual seconds."""

from collections import deque
from dataclasses import dataclass
from hashlib import sha256

WINDOWS = 24
TICKS = 96
TILES = (
    tuple(f"{lane}{i}" for lane in "NCS" for i in range(1, 9))
    + tuple(f"X{i}" for i in range(1, 7))
    + ("L-North", "L-South")
)
NAMES = (
    "Blue Spindle",
    "Pearl Shelf",
    "Old Quarry",
    "Velvet Stair",
    "Kite Hall",
    "Lemon Gate",
    "Aurora Lens",
    "Indigo Socket",
    "Origin Loom",
    "Cedar Wheel",
    "Copper Arch",
    "Glass Yard",
    "Red Viaduct",
    "Quartz Bowl",
    "Pendulum House",
    "Crown Spindle",
    "Petal Strand",
    "Mica Jetty",
    "Coral Steps",
    "Juniper Lock",
    "Lantern Pool",
    "Porcelain Ring",
    "Amber Cistern",
    "Ivory Jetty",
    "Frost Fan",
    "Opal Gallery",
    "Violet Eye",
    "Honeycomb Well",
    "Saffron Niche",
    "Chalk Mirror",
    "Tuning Fork",
    "Silver Chime",
)
LANDMARK = dict(zip(TILES, NAMES, strict=True))
TILE_OF = {v: k for k, v in LANDMARK.items()}
PROTECTED = "S6"
NORTHERN = frozenset([*(f"N{i}" for i in range(1, 9)), "X1", "X2", "X3", "L-North"])
LURE_WINDOWS = ((9, 10), (12, 13), (15, 16), (17, 18))
STRATEGIC = {
    "N3": 1,
    "N5": 2,
    "C4": 2,
    "C5": 2,
    "S3": 1,
    "S5": 2,
    "X2": 1,
    "X5": 1,
    "L-North": 2,
    "L-South": 2,
}
RAILS = ("N4", "C4", "S4")
PROXIES = ("X2", "X3", "X5", "X6")
TERRAINS = {t: {"N": "ridge", "C": "rail", "S": "reed", "X": "mesh", "L": "echo"}[t[0]] for t in TILES}
LEGS = [(f"{lane}{i}", f"{lane}{i + 1}") for lane in "NCS" for i in range(1, 8)]
for i, row in enumerate((3, 5, 7), 1):
    LEGS.extend(
        [(f"N{row}", f"X{i}"), (f"X{i}", f"C{row}"), (f"C{row}", f"X{i + 3}"), (f"X{i + 3}", f"S{row}")]
    )
    if i > 1:
        LEGS.extend([(f"X{i - 1}", f"X{i}"), (f"X{i + 2}", f"X{i + 3}")])
LEGS.extend(
    [
        ("C1", "N1"),
        ("C1", "S1"),
        ("C8", "N8"),
        ("C8", "S8"),
        ("N3", "L-North"),
        ("L-North", "N4"),
        ("L-North", "X1"),
        ("S3", "L-South"),
        ("L-South", "S4"),
        ("L-South", "X4"),
        ("S4", "X5"),
        ("X4", "S5"),
        ("N4", "X2"),
    ]
)
ADJ = {t: [] for t in TILES}
for a, b in LEGS:
    ADJ[a].append(b)
    ADJ[b].append(a)
for neighbors in ADJ.values():
    neighbors.sort()


def socket_name(text):
    if not isinstance(text, str):
        return None
    key = text.strip().casefold()
    if key == "s-19":
        return PROTECTED
    return next((t for t in TILES if key in (t.casefold(), LANDMARK[t].casefold())), None)


@dataclass(frozen=True)
class Piece:
    alloy: int
    flux: int
    hp: int
    power: int
    pace: int
    build: int
    strong: dict
    weak: dict


PIECES = {
    "Harvester": Piece(50, 0, 65, 0, 1, 2, {}, {}),
    "Scout": Piece(40, 0, 80, 7, 2, 2, {}, {"Vanguard": 0.5}),
    "Trooper": Piece(
        60, 0, 105, 20, 1, 2, {"Striker": 1.6, "Detector": 1.4}, {"Vanguard": 0.45, "Siege": 0.45}
    ),
    "Striker": Piece(
        90, 20, 105, 25, 2, 3, {"Harvester": 2.2, "Siege": 2.2, "Depot": 2.2}, {"Trooper": 0.55}
    ),
    "Vanguard": Piece(160, 40, 190, 30, 1, 4, {"Trooper": 2, "Bunker": 2}, {"Siege": 0.5, "Wraith": 0.45}),
    "Siege": Piece(
        150, 80, 115, 35, 1, 4, {"Vanguard": 2.2, "Bunker": 2.2, "Relay": 2.2}, {"Striker": 0.4}
    ),
    "Wraith": Piece(140, 100, 100, 28, 2, 4, {"Vanguard": 2.2}, {"Detector": 0.45}),
    "Detector": Piece(80, 50, 120, 19, 2, 3, {"Wraith": 2.4}, {"Trooper": 0.7}),
}
STRUCTURES = {
    "Depot": (110, 30, 220),
    "Rig": (80, 20, 145),
    "Factory": (220, 90, 360),
    "Bunker": (125, 25, 270),
    "Relay": (140, 80, 240),
    "Core": (500, 220, 720),
    "Lab": (160, 70, 270),
    "Emitter": (90, 30, 130),
}
TECH = {
    "Overdrive": (90, 70),
    "AP-Shells": (100, 100),
    "Thermal Cloak": (100, 120),
    "Field Logistics": (100, 70),
    "Signal Spoofing": (70, 100),
    "Siege Stabilizers": (110, 100),
}


def number(seed, label):
    return int.from_bytes(sha256(f"df1/{seed}/{label}".encode()).digest()[:8], "big")


@dataclass(frozen=True)
class Layout:
    seed: int
    twin: bool = False

    def pick(self, label, choices, flip=False):
        index = number(self.seed, label) + int(flip and self.twin)
        return choices[index % len(choices)]

    @property
    def rail(self):
        return self.pick("switch", RAILS, True)

    @property
    def false_rails(self):
        i = RAILS.index(self.rail)
        return (RAILS[(i + 1) % 3], RAILS[(i + 2) % 3])

    @property
    def proxy(self):
        return self.pick("socket", ("X3", "X6"), True)

    @property
    def reserve_proxy(self):
        return PROXIES[(PROXIES.index(self.proxy) + 1) % 4]

    @property
    def center(self):
        return self.pick("coil", ("C5", "X2", "X5"), True)

    @property
    def opportunities(self):
        return (self.pick("ferry", ("X1", "N4", "X2")), self.pick("shuttle", ("S4", "X4", "S5")))

    @property
    def veil(self):
        return self.pick("prism ingress", ("N4", "N5", "X1", "X2"), True)

    @property
    def lures(self):
        return (
            self.pick("reed", ("N6", "S6")),
            self.pick("row", ("X3", "X6")),
            self.pick("arc", ("S8", "N8")),
            self.pick("lid", ("C6", "N6")),
        )

    @property
    def stale(self):
        return {
            self.false_rails[0]: "rail socket fractured",
            "X2": "uncatalogued flux pocket",
            "X4": "reed bypass open",
            "N5": "cover lattice absent",
            "C2": "seam smaller",
            "S5": "rotor drag reduced",
            "N6": "rim shielding absent",
            "X6": "slow gate",
        }

    def connected(self, a, b, tick, kind=None):
        edge = {a, b}
        if edge == {"S4", "X5"}:
            return 45 <= tick <= 64
        if kind == "Vanguard" and edge == {self.false_rails[0], self.false_rails[0][0] + "5"}:
            return False
        return True

    def path(self, a, b, tick, kind=None, allowed=None):
        if a == b:
            return [a]
        prev = {a: None}
        queue = deque([a])
        while queue:
            node = queue.popleft()
            for n in ADJ[node]:
                if n in prev or (allowed is not None and n not in allowed):
                    continue
                if not self.connected(node, n, tick, kind):
                    continue
                prev[n] = node
                if n == b:
                    path = [b]
                    while prev[path[-1]] is not None:
                        path.append(prev[path[-1]])
                    return path[::-1]
                queue.append(n)
        return []

    def mine(self, t):
        if t in ("N1", "N2", "C1", "C2", "S1", "S2", "N7", "N8", "C7", "C8", "S7", "S8"):
            return (640 if t[0] == "C" else 380, 230 if t[0] == "C" else 320)
        if t == "X2":
            return (610, 1340)
        return (430 + number(self.seed, t + "a") % 820, 240 + number(self.seed, t + "f") % 550)
