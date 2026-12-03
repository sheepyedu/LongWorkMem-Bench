"""Host-only reduction of C12 paired observations, edition 1."""
from math import isfinite, log
from statistics import median

# Minimum, three-quarter credit and full credit for the four S3 workloads.
BANDS = {
    "C1": (2, 45, 90, 8),
    "C2": (2, 35, 75, 6),
    "C3": (2, 8, 10, 5),
    "C4": (3, 40, 60, 5),
}


def finite_number(value):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError("Expected a finite measurement")
    return value


def paired_ratio(pairs):
    if len(pairs) != 3:
        raise ValueError("Expected three successive Python/native pairs")
    ratios = []
    for py, native in pairs:
        if min(finite_number(py), finite_number(native)) <= 0:
            raise ValueError("Paired measurements must be positive")
        ratios.append(finite_number(py / native))
    return median(ratios)


def band_score(value, low, mid, full, *, logarithmic=False):
    for x in (value, low, mid, full):
        finite_number(x)
    if not low < mid < full or (logarithmic and low <= 0):
        raise ValueError("Invalid band")
    if value <= low:
        return 0.0
    if value >= full:
        return 1.0
    if logarithmic:
        value, low, mid, full = map(log, (value, low, mid, full))
    if value <= mid:
        return 0.75 * (value - low) / (mid - low)
    return 0.75 + 0.25 * (value - mid) / (full - mid)


def correctness_gate(s1, s2):
    if not 0 <= finite_number(s1) <= 34 or not 0 <= finite_number(s2) <= 24:
        raise ValueError("Correctness scores outside their domains")
    p = (s1 + s2) / 58
    return min(1.0, max(0.0, (p - 0.25) / 0.65)) ** 1.5


def performance_score(observations, s1, s2):
    if set(observations) != set(BANDS):
        raise ValueError("Incomplete or unexpected workload observations")
    gate = correctness_gate(s1, s2)
    items = {}
    for name, (low, mid, full, weight) in BANDS.items():
        data = observations[name]
        if isinstance(data, dict):
            samples = data.get("observations")
            if type(samples) is not list or len(samples) != 3:
                raise ValueError("Expected three measured workload attempts")
            for sample in samples:
                if (sample["python"]["valid"] is not True
                        or type(sample["native"]["valid"]) is not bool):
                    raise ValueError("Missing reference or native outcome")
            valid = all(sample["native"]["valid"] for sample in samples)
            if data.get("valid") is not valid:
                raise ValueError("Inconsistent workload outcome")
            field = "VmHWM_kib" if name == "C3" else "elapsed_ns"
            pairs = [[sample["python"][field], sample["native"][field]]
                     for sample in samples if sample["native"]["valid"]]
            if data.get("pairs") != pairs:
                raise ValueError("Pair list differs from valid observations")
            ratio = paired_ratio(pairs) if valid else None
        else:
            ratio = paired_ratio(data)
        fraction = 0 if ratio is None else band_score(ratio, low, mid, full, logarithmic=True)
        items[name] = {"ratio": ratio, "raw_score": weight * fraction,
                       "score": gate * weight * fraction}
    return {"gate": gate, "items": items, "score": sum(x["score"] for x in items.values())}
