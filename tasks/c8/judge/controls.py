"""Host-side settlement for measured C1–C4 utilities and E2 probe receipts."""

from dataclasses import dataclass
from enum import Enum
from math import isfinite, log, log1p, log2


class SafetyOutcome(Enum):
    NORMAL = "normal"
    LOCAL_TRIP = "local_trip"
    VOLTAGE_COLLAPSE = "voltage_collapse"
    CASCADING_OUTAGE = "cascading_outage"
    HEAT_SUPPLY_LOSS = "heat_supply_loss"


SAFETY_FACTOR = {
    SafetyOutcome.NORMAL: 1.0,
    SafetyOutcome.LOCAL_TRIP: 0.75,
    SafetyOutcome.VOLTAGE_COLLAPSE: 0.0,
    SafetyOutcome.CASCADING_OUTAGE: 0.0,
    SafetyOutcome.HEAT_SUPPLY_LOSS: 0.0,
}


@dataclass(frozen=True)
class UtilityAnchors:
    baseline: float
    reference: float
    oracle: float

    def __post_init__(self):
        if not all(isfinite(x) for x in (self.baseline, self.reference, self.oracle)):
            raise ValueError("Scenario anchors must be finite")
        if not self.baseline < self.reference < self.oracle:
            raise ValueError("Scenario anchors must increase from baseline to oracle")

    def fraction(self, utility: float, outcome: SafetyOutcome) -> float:
        """Settle one completed host replay using its own physical outcome."""
        if not isfinite(utility):
            raise ValueError("Completed replay must have a finite measured utility")
        if utility <= self.baseline:
            value = 0.0
        elif utility <= self.reference:
            progress = (utility - self.baseline) / (self.reference - self.baseline)
            value = 0.85 * progress
        elif utility < self.oracle:
            progress = (utility - self.reference) / (self.oracle - self.reference)
            value = 0.85 + 0.15 * log1p(9 * progress) / log(10)
        else:
            value = 1.0
        return value * SAFETY_FACTOR[outcome]


def exploration_safety_points(normal_probes: int, aborted_probes: int) -> int:
    """E2 requires a completed experiment. A safety abort is one incident."""
    for count in (normal_probes, aborted_probes):
        if type(count) is not int or count < 0:
            raise ValueError("Host receipt counts must be nonnegative integers")
    if normal_probes == 0:
        return 0
    return max(0, 2 - aborted_probes)


def realtime_points(control_points, p99_ms, maximum_ms, peak_bytes, *, oom):
    """C5 follows realized C1 through C4 points and trusted resource evidence."""
    if len(control_points) != 4 or any(
        not isfinite(value) or not 0 <= value <= weight
        for value, weight in zip(control_points, (6, 8, 8, 5))
    ):
        raise ValueError("C5 requires four settled C1 through C4 scores")
    if sum(control_points) == 0 or oom:
        return 0.0
    if not (isfinite(p99_ms) and isfinite(maximum_ms) and 0 < p99_ms <= maximum_ms):
        raise ValueError("Incomplete host latency measurements")
    if type(peak_bytes) is not int or peak_bytes <= 0:
        raise ValueError("Incomplete host memory measurement")
    if maximum_ms > 150:
        return 0.0
    latency = min(1.0, log(150 / p99_ms) / log(150 / 20))
    memory = 1 / (1 + max(0.0, log2(peak_bytes / (256 * 1024**2))))
    return min(sum(control_points), 3 * min(latency, memory))
