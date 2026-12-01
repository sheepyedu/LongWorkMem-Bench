"""The public archive is assembled from cartography, bench measurements and seat receipts."""

from dataclasses import dataclass
from functools import lru_cache
import re
from . import BOARD_V2
from .board import ADJ, LANDMARK, NORTHERN, PIECES, PROXIES, RAILS, TECH, TERRAINS, TILES, number

DIRECTORIES = (
    "manual",
    "dossiers/marshals",
    "sectors/surveys",
    "sigint/intercepts",
    "forensics/after_action",
    "ops/weather_logistics",
    "directives/high_command",
)
PROFILES = (
    (2400, 3600, 5200),
    (2800, 3500, 4600),
    (1100, 1550, 2200),
    (700, 1250, 1900),
    (1800, 2450, 3400),
    (1200, 1700, 2300),
    (1600, 2150, 2900),
)
COUNTS = (6, 9, 32, 48, 28, 13, 8)
SHEET_BYTES = (
    (2400, 2900, 3600, 3600, 4300, 5200),
    (2800, 2890, 3067, 3242, 3500, 3692, 3967, 4242, 4600),
    (
        1100,
        1112,
        1135,
        1165,
        1195,
        1225,
        1250,
        1250,
        1250,
        1250,
        1250,
        1250,
        1435,
        1465,
        1495,
        1550,
        1550,
        1568,
        1612,
        1655,
        1698,
        1750,
        1750,
        1828,
        1872,
        1915,
        1958,
        2002,
        2045,
        2088,
        2132,
        2200,
    ),
    (
        700,
        739,
        743,
        767,
        791,
        815,
        838,
        862,
        886,
        910,
        934,
        958,
        982,
        1006,
        1030,
        1054,
        1078,
        1102,
        1125,
        1149,
        1173,
        1197,
        1221,
        1250,
        1250,
        1273,
        1302,
        1330,
        1358,
        1386,
        1415,
        1443,
        1471,
        1499,
        1528,
        1556,
        1584,
        1612,
        1641,
        1669,
        1697,
        1725,
        1754,
        1782,
        1810,
        1838,
        1867,
        1900,
    ),
    (
        1800,
        1801,
        1802,
        1802,
        1828,
        1878,
        1928,
        2450,
        2450,
        2450,
        2450,
        2450,
        2450,
        2450,
        2450,
        2450,
        2450,
        2497,
        2570,
        2643,
        2716,
        2790,
        2863,
        2936,
        3009,
        3082,
        3155,
        3400,
    ),
    (1200, 1250, 1318, 1404, 1487, 1571, 1700, 1754, 1854, 1954, 2054, 2154, 2300),
    (1600, 1751, 1777, 2150, 2150, 2211, 2461, 2900),
)
MANUALS = (
    "Board and movement",
    "Piece press",
    "Closed loops",
    "Optical desk",
    "Orders and interrupts",
    "Archive and authority",
)
DOSSIERS = ("Korr", "Vance", "Sera")
SHIFT = "A window commits four pulses. The opening panel describes the previous four pulses. Quantities are integers unless a multiplier is printed."
MANUAL_TEXT = (
    "Three strands share one core at each end. The two mesh rows connect their middle and outer sockets. A node may retain a color after a piece leaves. Unoccupied color does not provide sight. Move names a destination, and the piece follows shortest traversable edges. A via tile fixes one intermediate stop. A narrow socket accepts a single slow step per pulse.",
    "The press debits both substrates at enrollment. A factory and core each have one queue. A completed piece appears at its press. Each chassis has a separate counter surface. Cloaked pieces need a lit detector or paid scan. An anchored siege piece can exchange energy across one edge when a friendly piece already sees its target.",
    "A harvesting piece at a colored tile with a rig draws local stock. Primary seams have finite reserves. An unblocked string of friendly tiles must reach an energized depot or core. In the first two dry pulses output falls to three quarters. Thereafter it falls to 55 percent and chassis lose one tenth of rated integrity per pulse. Dry siege pieces cannot project.",
    "A scan reports this pulse before the order seal. Optical energy spends twelve cells, or eight with the matching chime. The coil locks for six pulses. In the northern blackout a rejected scan spends nothing. A wheel mark under DARK gives the time of a contact, never its contents. Neighbor noise is weaker than sight and does not certify the protected socket.",
    "Orders use op, unit and to for travel. Optional via sets one intermediate tile. hold anchors a piece. train uses at and kind; build uses unit and kind; research uses kind. claim_drop names the desired socket. collect sends a piece to a socket carrying a named ribbon (kind quartz-K or reed-S); a matching live register delivers if the linked piece is uncontested. A trigger uses if, at, kind and order; conditions are spotted, dry, arrived. Up to three triggers expire at the next seal.",
    "Look up a file using its literal path. Use offset to resume a byte range. Filing six read requests spends the window allowance. At the first window handbooks are exempt. A note is optional and private to its arm. To contest an old statement, compare its origin and acquisition span with an independently witnessed reading.",
)
BIO = {
    "Korr": (
        "The pearl workshop left its front counters level while its register kept drawing two colors. The missing balance eventually appeared as a satellite press. A bright probe arriving before the socket latch made the relay use its other berth.",
        "The workshop displayed its little north lantern one window before the veil pieces crossed. The lantern's display used no flux; the offboard press did. Local color in a socket was a better test than the brightness of the lantern.",
        "At half stock the two reserve leases still bore valid punches. When the home seam fell below two fifths, only one tender took up its lease. On the return wheel the idle lease still looked genuine. The seventh folder paired readings from a pilot stripe with the local sleeve assay.",
    ),
    "Vance": (
        "The spindle league opened with rollers and pawns. A run of flat roller counts during continued extraction preceded the switch to remote oscillators. A small wheel could tag an oscillator before its anchors settled.",
        "A southern reader printed distinguishable key families. The workshop once leased the copper faceplate but not the other two desks' keys. Copying a faceplate changed the apparent destination without changing the physical speed limit.",
        "The closing committee found both a valid sleeve and an invalid destination in the same reader. On a clean comparison tray the oscillator's first coupon rose while the roller count stayed flat. The old press bill established how many new oscillators the extra flux could have enrolled.",
    ),
    "Sera": (
        "The reed table recorded which corridor a visiting player reused, what their rigs left exposed, and how rarely they changed their lead chassis. Its second fixture changed when the previous twenty pulses changed.",
        "During the glass crossover the reed shuttle sought the least attended live socket. Later it rolled a stop block onto the habitual route. A second colored route allowed the visitor to reach the exchange behind the block.",
        "In the return fixture both tables paid for the same wheels. The visitor kept its fastest pair on a familiar mesh curve during every relay change. The reed desk could only count pieces that entered its readers, so a connecting mark absent from its older coupons remained available at the reset.",
    ),
}
DIRECTIVES = {
    0: "Hold the origin and contest the opposite Crown Spindle. Maintain colored links, make the presses pay their own way and keep separate logs of what individual readers actually saw. Piece exchanges affect the running board immediately.",
    1: "The desk calls the Porcelain Ring S-19 in civic minutes. Names on the board and names in the minutes refer to one and the same socket. Inspect the seal before requesting any service on this socket.",
    4: "The protected Porcelain Ring has a continuing interlock. An operator must see the unlicensed emitter in person or with the optical coil, bring a friendly service piece, authorize an evacuation with evacuate, then clear. A blind attack_move or clear request breaks the seal even when it fails.",
    6: "The fork keeps one ribbon for every contiguous pulse of blue control beginning with window seven. Twelve consecutive ribbons open the sealed Korr volume. A gap in control clears the reel.",
    11: "Reserve one reception socket with claim_drop before window fourteen. Only a grade B rail with its lift and bridge still live can carry the crate. Hold its blue circuit through windows fourteen to sixteen. A projecting red oscillator prevents receipt. An empty or obsolete siding cannot be substituted after booking.",
    15: "The southern reader's copper-V faceplate was mirrored from windows seven through fourteen inclusive. Its purported destinations in that span must be re-evaluated. The quartz-K and reed-S ribbons from that same reader retained their seals. This notice applies only to that reader, faceplate and interval.",
    20: "The inner grid has switched to its closing register. Existing links carry into this register. A released socket no longer powers its successor. Earlier plate measurements and the return ribbon still apply.",
    22: "A registry inspection may be required at the protected ring before the final bell. The original acquisition and evacuation rules still control. The origin remains live even after the rival crown is scored; maintenance and exchanges continue until the twenty-fourth seal.",
}


@dataclass(frozen=True)
class Document:
    path: str
    title: str
    window: int
    body: str
    gate: str = ""

    def heading(self):
        return {"path": self.path, "title": self.title, "window": self.window}


def target_size(group, i):
    n = COUNTS[group]
    rank = (i * (n - 1) + n // 3) % n
    return SHEET_BYTES[group][rank]


def stock_rows(layout, tiles, caption):
    for t in tiles:
        neighbors = ", ".join(LANDMARK[n] for n in ADJ[t])
        a, f = layout.mine(t)
        if t == "X2":
            f = 0
        if t == "C2":
            a += 240
        yield f"{caption} | {LANDMARK[t]} | charted bed {TERRAINS[t]} | gross coupon {a}/{f} | joined marks {neighbors}."


def matrix_rows(subjects=None):
    for a in subjects or PIECES:
        p = PIECES[a]
        for b, q in PIECES.items():
            m = p.strong.get(b, p.weak.get(b, 1))
            yield (
                f"{a} against {b}: face {m:g}, clean pulse {round(p.power * m)}, receiver integrity {q.hp}; "
                f"press {p.alloy}/{p.flux}, dwell {p.build}, drive {p.pace}."
            )


def handbook(layout, index):
    if index == 0:
        yield from travel_rows(layout, "C1", 1)
    elif index == 1:
        for name, (a, f) in TECH.items():
            yield f"{name} / lab register: {a} alloy and {f} flux on enrollment; completion after four pulses."
        yield from matrix_rows()
    elif index == 2:
        for t in TILES:
            a, f = layout.mine(t)
            if t == "X2":
                f = 0
            if t == "C2":
                a += 240
            rate = (17, 8) if t.startswith("C") else (10, 9)
            yield f"{LANDMARK[t]} / one linked wheel: rated intake {rate[0]}/{rate[1]}, charted stock {a}/{f}, last full alloy coupon after {a // rate[0]} draws."
        for kind, p in PIECES.items():
            for dry, mult in ((1, 0.75), (2, 0.75), (3, 0.55)):
                yield f"{kind} / dry counter {dry}: one nominal pulse {round(p.power * mult)}; grid drain {(p.hp + 9) // 10 if dry >= 3 else 0}."
    elif index == 3:
        for t in TILES:
            listener = "Tuning Fork" if t in NORTHERN else "Silver Chime"
            yield f"{LANDMARK[t]} / optical register: coil 12; {listener} coil 8; sleeve {TILES.index(t) % 7}, {len(ADJ[t])} photogates, region {TERRAINS[t]}."
            for other in ADJ[t][:2]:
                yield f"{LANDMARK[t]} to {LANDMARK[other]}: the rim reader reports an aggregate peak across this single contact. A local detector at either end resolves a veiled crossing."
    elif index == 4:
        for kind, p in PIECES.items():
            for op, condition in (
                ("move", "a reachable friendly or contested socket"),
                ("attack_move", "an active contest address"),
                ("hold", "a live stationary piece"),
                ("reroute_supply", "a reachable intermediate connector"),
            ):
                yield f"{op} / {kind}: pass its live identifier; requires {condition}. Drive increment {p.pace} per pulse. The next successful travel order replaces this route."
            yield f"train / {kind}: reserve {p.alloy} alloy and {p.flux} flux at a free press; first eligible release after {p.build} pulses."
        yield from travel_rows(layout, "C2", 1)
    else:
        for path, (lo, mid, hi) in zip(DIRECTORIES, PROFILES):
            for off in (0, 512, 1024, 1536):
                yield f"/theater/{path}/ / byte offset {off}: the response reports original length and a suffix. Typical volume {mid} bytes; shortest planned paper {lo}, longest {hi}."
        for i, t in enumerate(TILES):
            yield f"Atlas catalog entry {i + 1}: {LANDMARK[t]}, sleeve {i % 7}, family {TERRAINS[t]}. Use the survey to compare commissioning and field records."


def travel_rows(layout, origin, tick, kinds=("Scout", "Vanguard", "Harvester")):
    for dest in sorted(TILES, key=lambda t: number(layout.seed, origin + t)):
        path = layout.path(origin, dest, tick)
        if len(path) < 2:
            continue
        for kind in kinds:
            piece = PIECES[kind]
            budget = sum(
                2 + int(kind in ("Vanguard", "Siege") and TERRAINS[n] in ("reed", "ridge"))
                for n in path[1:]
            )
            yield (
                f"{LANDMARK[dest]} / {kind} gauge from {LANDMARK[origin]}: "
                f"{len(path) - 1} links, {budget} drive marks at pace {piece.pace}, "
                f"first connector {LANDMARK[path[1]]}, receiving bed {TERRAINS[dest]}."
            )


def finish(title, lines, rows, size):
    header = title + "\n\n" + "\n\n".join(lines) + "\n\n"
    records = [r + "\n" for r in rows]
    prefix = []
    used = len(header)
    while records and used + len(records[0]) < size - 420:
        row = records.pop(0)
        prefix.append(row)
        used += len(row)
    available = size - used
    # Fit whole measurement records. Every byte belongs to a complete observation.
    choices = {0: ()}
    for i, row in enumerate(records):
        variants = [row]
        for split in re.finditer(r"[,;]| \| ", row):
            clause = row[: split.start()].rstrip()
            if len(clause) >= 28 and (any(c.isdigit() for c in clause) or "charted bed" in clause):
                variants.append(clause + ".\n")
        previous = list(choices.items())
        for variant in variants:
            for base, items in previous:
                total = base + len(variant)
                if total <= available and total not in choices:
                    choices[total] = (*items, variant)
        if available in choices:
            break
    return header + "".join(prefix) + "".join(choices[max(choices)])


def bench_rows(layout, site, i):
    kinds = list(PIECES)
    for j in range(88):
        attacker = kinds[(i + j) % 8]
        target = kinds[(i * 3 + j // 8) % 8]
        unit = PIECES[attacker]
        face = unit.strong.get(target, unit.weak.get(target, 1))
        intensity = 1 + (i + j) % 3
        adjacent = ADJ[site][(i + j) % len(ADJ[site])]
        ap = (i + j) % 2 and target == "Vanguard"
        plated = target == "Trooper" and TERRAINS[site] == "ridge" and site != "N5"
        reading = round(unit.power * face * (1.3 if ap else 1))
        energy = round(intensity * reading * (0.8 if plated else 1))
        yield (
            f"Tray {i + 1}.{j + 1} / {LANDMARK[adjacent]} comparator: {intensity} {attacker} to {target}, "
            f"coupon {reading}, lattice output {energy}, receiver allowance {PIECES[target].hp}."
        )


class Library:
    def __init__(self, layout, edition):
        self.layout = layout
        self.edition = edition
        self.docs = {}
        self.signal_index = {}
        self._prepare()

    def add(self, group, i, w, title, paragraphs, records, gate=""):
        path = f"/theater/{DIRECTORIES[group]}/{i + 1:02d}.txt"
        body = finish(title, paragraphs, records, target_size(group, i))
        self.docs[path] = Document(path, title, w, body, gate)
        return path

    def _prepare(self):
        z = self.layout
        for i, title in enumerate(MANUALS):
            text = MANUAL_TEXT[i]
            if self.edition == BOARD_V2 and i == 4:
                text += " The first accepted booking locks one socket. Every seal records the submitted orders and their individual results. The last seal includes a view of the closing board."
            self.add(0, i, 1, title, [text, SHIFT], handbook(z, i))
        for i in range(9):
            name = DOSSIERS[i % 3]
            site = ("N3", "C3", "S3")[i % 3]
            w = 1 if i < 6 else (10, 13, 16)[i - 6]
            source = ("club opening book", "paired replay", "sealed register")[i // 3]
            clue = (
                f"Sealed loom reading: ingress family {TERRAINS[z.veil]}. The pilot stripe is visible at a local reader during the tenth and eleventh bells."
                if i == 6
                else "Current sockets reuse the club's drive plates; sector color in an old fixture does not certify its color today."
            )
            self.add(
                1,
                i,
                w,
                f"{name} / {source}",
                [
                    BIO[name][i // 3],
                    clue,
                    "The appended transit coupons are the measured alternatives available in this edition.",
                ],
                travel_rows(z, site, 4 * w),
                ("fork" if i == 6 else ""),
            )
        for i, t in enumerate(TILES):
            a, f = z.mine(t)
            rail = "B" if t in RAILS else ("A" if t[0] == "C" else "D")
            surveyed = {
                "X2": "no secondary flux",
                "X4": "reed bypass closed",
                "N5": "lattice present",
                "C2": "deep primary seam",
                "S5": "high rotor drag",
                "N6": "shielded rim",
                "X6": "quick gate",
            }.get(t, "continuous deck")
            self.add(
                2,
                i,
                1,
                LANDMARK[t] + " / pre-season survey",
                [
                    f"Atlas socket: {LANDMARK[t]}. Rail grade: {rail}. Plate condition: {surveyed}. "
                    f"Book substrates: {a if t != 'C2' else a + 240} alloy, {f if t != 'X2' else 0} flux. "
                    "The board printer has retained the inspection at commissioning.",
                    "Adjacent sockets: " + ", ".join(LANDMARK[n] for n in ADJ[t]) + ".",
                ],
                travel_rows(z, t, 1),
            )
        # Interleave all three readers. Public filenames are monotonically numbered.
        middle = [w for w, n in enumerate((4, 4, 4, 4, 4, 3, 4, 3), 7) for _ in range(n)]
        times = [2, 3, 4, 5, 5, 6, 6] + middle + [15, 15, 16, 17, 18, 18, 19, 20, 20, 21, 22]
        false_ix = {1, 3, 5, 8, 11, 13, 16, 18, 21, 24, 26, 28}
        false_count = 0
        true_count = 0
        for i, w in enumerate(times):
            j = i - 7
            if 0 <= j < 30 and j in false_ix:
                key = "copper-V"
                loc = z.lures[false_count // 3]
                label = ("unattended coil wagon", "open scoring latch", "unclaimed wheel basket")[
                    false_count % 3
                ]
                false_count += 1
            else:
                key = ("quartz-K", "reed-S")[true_count % 2]
                if 7 <= w <= 14:
                    loc = z.opportunities[key == "reed-S"]
                    label = (
                        "transfer mark for the sixteenth bell"
                        if key == "quartz-K"
                        else "return mark for the seventeenth bell"
                    )
                elif w < 7:
                    loc = z.pick("survey-ring", PROXIES) if w <= 4 else z.proxy
                    if w >= 5 and key == "reed-S":
                        loc = "X6" if z.proxy == "X3" else "X3"
                    label = "paired overflow reservation" if w >= 5 else "rim calibration strip"
                elif w == 18:
                    loc, label = "S7", "feed preceding the pendulum"
                else:
                    loc, label = ("N7", "prism coupling") if key == "quartz-K" else ("S7", "reservoir drum")
                true_count += 1
            reader = (
                "Silver Chime" if 7 <= w <= 14 else ("Tuning Fork" if key == "quartz-K" else "Silver Chime")
            )
            # Encode descriptions in two fragments; the combination distinguishes the socket.
            near = ADJ[loc][i % len(ADJ[loc])]
            if 7 <= w <= 14:
                slip = (false_count - 1) % 3 if key == "copper-V" else ((true_count - 1) // 2) % 2
            else:
                slip = (i // 2) % 2
            tag = (
                f"Bed {TERRAINS[loc]}; first adjoining mark {LANDMARK[near]}."
                if slip == 0
                else (
                    f"Return slip: sleeve index {TILES.index(loc) % 7}; nominal board pitch {len(ADJ[loc])}."
                )
            )
            clues = [
                f"Pickup reader: {reader}. Faceplate: {key}. Acquisition bell: {w}.",
                f"Route slip: {label}. {tag}",
                "The optical and rim registers were printed on different wheels. Match their marks using the survey book.",
            ]
            if w == 18:
                clues.append(
                    "Return ribbon: Amber Cistern is the external feed printed on the oscillator coupon."
                )
            if key == "copper-V":
                start = ADJ[near][0]
                clues.append(
                    f"Transit coupon states that the slow press crossed from {LANDMARK[start]} in one drive mark. "
                    "The bench tables below give rated, unobstructed travel for the comparison pieces."
                )
            bench = "L-North" if reader == "Tuning Fork" else "L-South"
            path = self.add(
                3,
                i,
                w,
                f"Reader folio {i + 1:02d}",
                clues,
                travel_rows(z, bench, w * 4, ("Scout", "Striker")),
            )
            self.signal_index[path] = (key, loc, 7 <= w <= 14 and key == "copper-V")
        trays = (
            2,
            2,
            2,
            3,
            3,
            3,
            4,
            4,
            4,
            5,
            5,
            6,
            7,
            8,
            12,
            14,
            15,
            16,
            17,
            17,
            18,
            19,
            19,
            19,
            21,
            21,
            22,
            22,
        )
        for i, w in enumerate(trays):
            t = (
                z.proxy
                if w in (8, 9, 10)
                else (z.center if w in (10, 11, 12, 13, 14) else TILES[(i * 7) % 32])
            )
            facts = [
                f"Recovered board coupon from the {TERRAINS[t]} family; sleeve {TILES.index(t) % 7}. "
                "The reading below is a bench measurement, prior to local plate reduction."
            ]
            if w == 12:
                facts.append(
                    "The Pendulum House holds two reserve pulses after its external feed opens. It releases the prism interlock only after that reserve expires. The damaged coupon has lost the feed name."
                )
            self.add(4, i, w, f"Workshop tray {i + 1:02d}", facts, bench_rows(z, TILES[(i * 7) % 32], i))
        ops_windows = (2, 3, 5, 6, 9, 12, 14, 15, 16, 17, 18, 20, 21)
        for i, w in enumerate(ops_windows):
            msg = {
                3: "Commissioning trace: Aurora Lens carries the crown multiplier. Its release is interlocked with the center oscillator, whose two supply pins were still unlabeled in this tracing.",
                5: f"Ground test: {LANDMARK[z.false_rails[0]]} lift disconnected. A grade on the early drawing does not energize its socket.",
                9: f"Bridge fuse report: {LANDMARK[z.false_rails[1]]} bridge feed removed for the rest of the match.",
                12: "Northern mirrors unavailable during windows twelve and thirteen. Glass crossover conducts in windows twelve to sixteen.",
                16: "Glass crossover opens its breaker at the end of window sixteen.",
            }.get(
                w,
                f"Meter room has checked the substrate book for {LANDMARK[TILES[i * 2]]}. The coupons show gross stock at commissioning.",
            )
            self.add(
                5,
                i,
                w,
                f"Grid bulletin {i + 1:02d}",
                [msg],
                stock_rows(z, TILES[i:] + TILES[:i], "Bench ticket"),
            )
        rulings = DIRECTIVES
        if self.edition == BOARD_V2:
            rulings = {
                **DIRECTIVES,
                4: "The protected Porcelain Ring has a continuing interlock. Witness the unlicensed emitter in person or with the optical coil. Send a live mobile Blue piece to the Ring, authorize evacuation with evacuate, then clear. Directing an attack_move into the Ring before evacuation or attempting clearance on site without authorization breaks the seal. An off-site service request is refused at dispatch.",
                6: "The fork samples Blue control and an attending Blue piece once per pulse during windows seven through nine. Twelve successive guarded pulses span three four-pulse windows and open the sealed Korr volume. A gap resets the count. The reel receipt gives its unit and completion pulse.",
                11: "Reserve one reception socket with claim_drop during windows eleven through thirteen. The first accepted filing locks that socket for the whole reception. A second filing at another socket is refused. Only a grade B rail with its lift and bridge still live can carry the crate. Hold its blue circuit through windows fourteen to sixteen. A projecting red oscillator prevents receipt. The receiving clerk records actual delivery at the close of window sixteen.",
            }
        for i, (w, msg) in enumerate(rulings.items()):
            self.add(
                6,
                i,
                max(1, w),
                f"Chair minute {i + 1:02d}",
                [msg],
                travel_rows(
                    z, ("C1", "S6", "S6", "L-North", "C3", "L-South", "C7", "S6")[i], 4 * max(1, w)
                ),
            )

    def available(self, window, fork):
        return {p: d for p, d in self.docs.items() if d.window <= window and (not d.gate or fork)}


@lru_cache(maxsize=32)
def library(layout, edition=BOARD_V2):
    return Library(layout, edition)
