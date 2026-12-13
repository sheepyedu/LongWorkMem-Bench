"""Draw full-scale civil work orders from a precomputed Orekit contact atlas."""

from collections import defaultdict
from dataclasses import dataclass, replace, field
from hashlib import sha256
import json
from pathlib import Path
import numpy as np
from .contract import FLEET, REQUESTS, DOCUMENTS
from .geometry import HORIZON
from .history import Register, client_rules, closure, identifiers, label


def seed(namespace, group, case):
    return int.from_bytes(
        sha256(f"C11.2|17217|{namespace}|{group}|{case}".encode()).digest()[:8], "big"
    )


@dataclass
class Mission:
    horizon: int
    stage: int
    sat: list
    station: list
    job: list
    arcs: list
    solar: list
    closures: list
    locked: list
    cloudy: list
    incident: int = 0
    incumbent: list = field(default_factory=list)

    # Sat: registry shell plane capacity initial reserve buffer slew cooldown
    # Station: number network antennas fee. Job: city customer value size deadline looks mode net fence substitute.
    # Arc: kind source destination time end roll pitch yaw receiver-roll pitch yaw watts capacity.
    def write(self, path):
        with path.open("w") as f:
            self.emit(f)

    def emit(self, f):
        tables = (
            self.sat,
            self.station,
            self.job,
            self.arcs,
            self.solar,
            self.closures,
            self.locked,
            self.incumbent,
            self.cloudy,
        )
        print(
            "ORBIT2",
            self.horizon,
            self.stage,
            self.incident,
            *(len(t) for t in tables),
            file=f,
        )
        for table in tables:
            f.writelines(" ".join(map(str, row)) + "\n" for row in table)


class Atlas:
    def __init__(self, root):
        self.meta = json.loads((root / "catalog.json").read_bytes())
        self.reg = Register.from_fleet(self.meta["fleet"])
        with np.load(root / "contacts.npz") as z:
            self.image = z["image"]
            self.ground = z["ground"]
            self.cross = z["cross"]
            self.power = z["power"]
        self.index = defaultdict(list)
        for i, row in enumerate(self.image):
            self.index[int(row[1])].append(i)
        self.index = {k: np.array(v) for k, v in self.index.items()}

        # Each of the 676 dated engineering records governs one qualification reservation.
        # Its interval contains a geometrically valid contact for the cited component or site.
        self.reservations = {}
        self.contact_evidence = {}
        for stage, files in enumerate(DOCUMENTS, 1):
            for i in range(files):
                d = i % 7
                sv = (i * 17 + stage * 11) % min(180 + 20 * (stage - 1), 240)
                if d in (3, 4):
                    sid = (i * 13 + stage) % 42
                    rows = self.ground[self.ground[:, 1] == sid]
                    key = label("GS", sid)
                    subject = sid
                else:
                    rows = self.ground[self.ground[:, 0] == sv]
                    key = identifiers(self.meta["fleet"][sv])["serial"]
                    subject = -1 - sv
                row = rows[(i * 677 + stage * 191) % len(rows)]
                t = int(row[2])
                a = max(0, t - 30 - 10 * (i % 6))
                self.reservations[stage, i] = (
                    subject,
                    key,
                    a,
                    min(HORIZON, t + 75 + 15 * (i % 11)),
                )
                self.contact_evidence[stage, i] = tuple(map(int, row))

    def draw(
        self,
        namespace,
        group,
        index,
        *,
        count=None,
        vehicles=None,
        sites=None,
        horizon=43200,
    ):
        g = "ABCDEF".index(group)
        n = REQUESTS[g] if count is None else count
        ns = FLEET[g] if vehicles is None else vehicles
        ng = 36 if group == "A" else 42
        if sites is not None:
            ng = sites
        stage = min(g + 1, 5)
        rng = np.random.default_rng(seed(namespace, group, index))
        profiles = ["A", "B", "C", "D"]
        pattern = group if g < 4 else profiles[index % 4]
        sats = [
            (i, s["shell"], s["plane"], 1_200_000, 720_000, 144_000, 720, 8400, 24)
            for i, s in enumerate(self.meta["fleet"][:ns])
        ]
        stations = [
            (
                s["id"],
                s["net"],
                s["antennas"],
                (2 + (s["id"] % 3)) if s["kind"] == "commercial" else 0,
            )
            for s in self.meta["stations"][:ng]
        ]
        solar = self.power[(self.power[:, 0] < ns) & (self.power[:, 1] < horizon)]
        # Location-dependent feasibility and stereo pair discovery come from the actual orbit crossing times.
        windows = {}
        for city, ids in self.index.items():
            rr = self.image[ids]
            ok = (rr[:, 0] < ns) & (rr[:, 2] + 12 < horizon) & (rr[:, 2] > 12)
            if ok.any():
                windows[city] = rr[ok]
        cities = np.array(sorted(windows))
        if not len(cities):
            raise ValueError("No visible targets")
        if pattern == "A":
            centers = rng.choice(cities, min(18, len(cities)), replace=False)
            loc = np.array([(c["lon"], c["lat"]) for c in self.meta["targets"]])
            dist = np.abs(loc[cities, None, :] - loc[centers])
            dist[:, :, 0] = np.minimum(dist[:, :, 0], 360 - dist[:, :, 0]) * np.cos(
                np.radians(loc[cities, 1, None])
            )
            weights = 0.02 + np.exp(-np.square(dist).sum(-1).min(axis=1) / 95)
        else:
            weights = np.ones(len(cities))
        weights /= weights.sum()
        jobs = []
        arcs = []
        target_ids = rng.choice(cities, n, p=weights)
        for j, city in enumerate(target_ids):
            client = int(rng.integers(35))
            home, _, _, _ = client_rules(client, stage)
            options = windows[city]
            size = int(rng.integers(12, 58))
            v = int(rng.integers(80, 580))
            looks = 2 if rng.random() < (0.42 if pattern == "C" else 0.065) else 1
            mode = 0 if j % 5 else 1  # optical, radar
            start = int(rng.integers(0, max(1, horizon // 4)))
            deadline = int(rng.integers(max(start + 35, horizon // 2), horizon + 1))
            eligible = options[
                (options[:, 2] >= start) & (options[:, 2] < deadline - 10)
            ]
            if len(eligible) > 10:
                eligible = eligible[rng.choice(len(eligible), 10, replace=False)]
            jobs.append((int(city), client, v, size, deadline, looks, mode, home, 0, 0))
            for sat, _, t, roll, pitch in eligible:
                radar = sats[sat][1] == 2
                dt = 8 if radar else 5
                arcs.append(
                    (
                        0,
                        int(sat),
                        j,
                        int(t),
                        int(t) + dt,
                        int(roll),
                        int(pitch),
                        int(roll) // 8,
                        0,
                        0,
                        0,
                        84 if radar else 30,
                        size * (2 if radar else 1),
                    )
                )

        def select(a, n):
            if len(a) > n:
                a = a[rng.choice(len(a), n, replace=False)]
            return a

        down = self.ground[
            (self.ground[:, 0] < ns)
            & (self.ground[:, 1] < ng)
            & (self.ground[:, 2] + 12 <= horizon)
        ]
        cr = self.cross[
            (self.cross[:, 0] < ns)
            & (self.cross[:, 1] < ns)
            & (self.cross[:, 2] + 12 <= horizon)
        ]
        # A large mission exposes contacts independent of the candidate chosen by the solver.
        for s, d, t, r, p in select(down, max(200, n * 4)):
            arcs.append(
                (
                    2,
                    int(s),
                    int(d),
                    int(t),
                    int(t) + 10,
                    int(r),
                    int(p),
                    int(r) // 10,
                    0,
                    0,
                    0,
                    24,
                    160,
                )
            )
        for s, d, t, r, p, rr, pp in select(
            cr,
            max(
                180,
                n * (5 if pattern == "B" else 4),
                140000 - len(arcs) if group == "F" and n == 8000 else 0,
            ),
        ):
            arcs.append(
                (
                    1,
                    int(s),
                    int(d),
                    int(t),
                    int(t) + 8,
                    int(r),
                    int(p),
                    int(r) // 10,
                    int(rr),
                    int(pp),
                    int(rr) // 10,
                    40,
                    140,
                )
            )
        rng.shuffle(arcs)
        return Mission(
            horizon,
            stage,
            sats,
            stations,
            jobs,
            arcs,
            [tuple(map(int, r)) for r in solar],
            [],
            [],
            [],
        )

    def effective(self, m, *, asof=None):
        stage = m.stage if asof is None else asof
        fleet = []
        for row in m.sat:
            r = list(row)
            reserve, rate, heat = self.reg.health(r[0], stage)
            r[5] = r[3] * reserve // 100
            r[7:9] = rate, heat
            fleet.append(tuple(r))
        jobs = []
        for row in m.job:
            r = list(row)
            net, restricted, sub, _ = client_rules(r[1], stage)
            r[7:10] = net, int(restricted), int(sub)
            jobs.append(tuple(r))
        station_row = {r[0]: i for i, r in enumerate(m.station)}
        fleet_row = {r[0]: i for i, r in enumerate(m.sat)}
        blocks = [
            (i, a, min(b, m.horizon))
            for sid, i in station_row.items()
            for a, b in closure(sid, stage)
            if a < m.horizon
        ]
        for (issued, _), (target, key, a, b) in self.reservations.items():
            if issued > stage or a >= m.horizon:
                continue
            if target >= 0 and target in station_row:
                blocks.append((station_row[target], a, min(b, m.horizon)))
            if target < 0 and -1 - target in fleet_row:
                blocks.append((-1 - fleet_row[-1 - target], a, min(b, m.horizon)))
        return replace(m, sat=fleet, job=jobs, closures=blocks)
