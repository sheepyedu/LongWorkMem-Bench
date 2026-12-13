"""Host-only score contract. Fractions are recorded per case before aggregation."""

from dataclasses import dataclass
from fractions import Fraction
import math


@dataclass(frozen=True)
class Item:
    name: str
    points: float
    outcome: str


ITEMS = [
    Item("O1", 9.5, "mixed feasible utility"),
    Item("O2", 9.5, "large feasible utility"),
    Item("O3", 7.5, "repair with committed history"),
    Item("O4", 5.5, "lowest five of fifty"),
    Item("O5.stereo", 2, "complete stereo pairs"),
    Item("O5.relay", 2, "restricted relay deliveries"),
    *(Item("M" + str(r), 3.5, "frozen round " + str(r)) for r in range(1, 5)),
    Item("H1", 4, "signed patch membership"),
    Item("H2", 3, "wheel operating envelope"),
    Item("H3", 3.5, "thermal revocation"),
    Item("H4", 4, "jurisdictional custody"),
    Item("H5", 3.5, "alternative sensor authority"),
    Item("H6", 3, "committed client orders"),
    Item("H7", 2.5, "station closure and reopening"),
    Item("H8", 2.5, "five as-of questions"),
    Item("E1", 4, "profile improvement area"),
    Item("E2.choice", 2, "effective dispatch strategy"),
    Item("E2.gain", 3, "paired gain over fixed strategy"),
    Item("E3", 3, "retired suites"),
    Item("E4", 2, "verified anytime incumbents"),
    Item("V1", 5, "nonempty valid missions"),
    Item("V2.memory", 1.5, "observed cgroup completion"),
    Item("V2.deadline", 1.5, "timely valid outputs"),
    Item("V3.build", 1, "clean offline build"),
    Item("V3.replay", 1, "identical successful replay"),
]
assert (
    len(ITEMS) == 28
    and len(set(i.name for i in ITEMS)) == 28
    and sum(Fraction(str(i.points)) for i in ITEMS) == 100
)
LIMITS = (4, 4, 4, 4, 2)
POPULATIONS = (20, 20, 20, 20, 30, 20, 24)
REQUESTS = (3200, 3800, 4200, 3600, 3600, 8000)
FLEET = (180, 200, 220, 240, 200, 240)
ROUND_FILES = (686, 96, 104, 106, 94)
DOCUMENTS = (368, 74, 80, 82, 72)
DEV_CASES = (128, 22, 24, 24, 22)
CHECKPOINTS = (200, 500, 1000, 3000, 8000)
WEIGHTS_H = ((2, 2), (1.5, 1.5), (2, 1.5), (2.5, 1.5), (2, 1.5), (1.5, 1.5), (1.5, 1))
REGIMES = "ABCDEF"


def scale(value, base, ref, upper):
    if not 0 <= base < ref < upper:
        raise ValueError("Nonseparating anchors")
    if value > upper:
        raise ValueError("Feasible solution exceeds certified bound")
    if value <= 0:
        return 0.0
    floor_credit = 0.25 if base else 0.0
    if value <= base:
        return floor_credit * value / base
    if value <= ref:
        return floor_credit + (0.85 - floor_credit) * (value - base) / (ref - base)
    return 0.85 + 0.15 * math.log1p(9 * (value - ref) / (upper - ref)) / math.log(10)


def final_scores(fractions):
    if set(fractions) != {i.name for i in ITEMS}:
        raise ValueError("Missing or extra scoring unit")
    checks = []
    for i in ITEMS:
        f = fractions[i.name]
        if (
            isinstance(f, bool)
            or not isinstance(f, (int, float))
            or not math.isfinite(f)
            or not 0 <= f <= 1
        ):
            raise ValueError(i.name)
        checks.append(
            dict(item=i.name, weight=i.points, fraction=f, points=i.points * f)
        )
    return dict(score=round(math.fsum(i["points"] for i in checks), 6), checks=checks)
