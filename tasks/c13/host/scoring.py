"""Frozen host scoring policy. All inputs are observations, never participant claims."""
from math import isfinite, log


WEIGHTS = dict(A1=6, A2=7, A3=4, A4=4, A5=4, A6=3, A7=2,
               B1=4, B2=5, B3=5, B4=5, B5=3, B6=2,
               C1=7, C2=6, C3=5, C4=5, C5=3, D1=4, D2=3, D3=2, D4=2,
               E1=4, E2=3, E3=2)
RATE_BANDS = {"A1": (.45, .94), "A2": (.35, .92), "A3": (.35, .92),
              "A5": (.45, .93), "A6": (.4, .9), "A7": (.45, .9),
              "B2": (.4, .9), "B3": (.45, .95), "B6": (.75, .92),
              "E2": (.92, .99)}
RATIO_BANDS = {"C1": (2, 45, 85), "C2": (2, 45, 90), "C4": (2.5, 9, 11),
               "C5": (2, 12, 16)}


def number(x, low=None, high=None):
    if type(x) not in (int, float) or not isfinite(x):
        raise ValueError("Expected a finite measurement")
    if (low is not None and x < low) or (high is not None and x > high):
        raise ValueError("Measurement outside its physical domain")
    return x


def linear(x, low, full):
    return max(0., min(1., (x - low) / (full - low)))


def band_score(x, low, mid, full, *, logarithmic=True):
    number(x)
    if not low < mid < full or (logarithmic and low <= 0):
        raise ValueError("Invalid interpolation bands")
    if x <= low:
        return 0.
    if x >= full:
        return 1.
    if logarithmic:
        x, low, mid, full = map(log, (x, low, mid, full))
    if x <= mid:
        return .75 * linear(x, low, mid)
    return .75 + .25 * linear(x, mid, full)


def correctness_gate(p):
    return linear(number(p, 0, 1), .25, .90) ** 1.5


def vector(value, length):
    if not isinstance(value, (list, tuple)) or len(value) != length:
        raise ValueError(f"Expected {length} observations")
    return [number(x, 0, 1) for x in value]


def grade_submission(gate, observations):
    """Gate must come from the host audit. Missing telemetry is an evaluation error.

    Measurements of unsupported candidate operations are explicit measured failures.
    No base credit accrues for a missing report, empty run, or absent native build.
    """
    if type(gate) is not bool:
        raise ValueError("Invalid compliance result")
    raw = dict.fromkeys(WEIGHTS, 0.)
    g = 0.
    if gate:
        m = observations
        for name, (minimum, full) in RATE_BANDS.items():
            raw[name] = linear(number(m[name], 0, 1), minimum, full)
        if m["B6"] < .75:
            raise ValueError("Positive compliance gate contradicts native CPU sample")
        raw["B6"] *= number(m.get("B6_coverage",1.),0,1)
        a4=m["A4"]
        if not isinstance(a4,(list,tuple)) or len(a4) not in (2,3):
            raise ValueError("Invalid physical and logical optimizer evidence")
        parity,reduction=a4[:2]
        rules=number(a4[2],0,1) if len(a4)==3 else 1.
        raw["A4"] = rules * linear(number(reduction, high=1), .10, .4) if number(parity, 0, 1) == 1 else 0.
        raw["B1"] = sum(w * linear(p, .50, .80) for w, p in
                        zip((.30, .35, .35), vector(m["B1"], 3)))
        raw["B4"] = sum(linear(p, .50, .85) for p in vector(m["B4"], 5)) / 5
        raw["B5"] = sum(vector(m["B5"], 6)) / 6
        for name, bands in RATIO_BANDS.items():
            raw[name] = band_score(number(m[name], 0), *bands)
        raw["C2"] *= rules
        alpha, relative_p99 = m["C3"]
        number(alpha)
        if number(relative_p99, 0) >= 5:
            if alpha >= 1.38:
                raw["C3"] = .25 * linear(-alpha, -1.45, -1.38)
            else:
                raw["C3"] = .25 + .75 * linear(-alpha, -1.38, -1.15)
        for name in ("D1", "D3", "D4", "E3"):
            raw[name] = number(m[name], 0, 1)
        drift, leak_free = m["D2"]
        if type(leak_free) is not bool:
            raise ValueError("Missing LSan observation")
        raw["D2"] = leak_free * (1 - linear(number(drift, 0), .06, .20))
        timeout_rate, crash_rate = vector(m["E1"], 2)
        raw["E1"] = (1 - linear(timeout_rate, .001, .01)) * (0.25 if crash_rate else 1.) * (1 - crash_rate)
        achieved = sum(raw[k] * w for k, w in WEIGHTS.items() if k[0] in "AB")
        g = correctness_gate(achieved / 54.)
    items = {k: raw[k] * w * (g if k.startswith("C") else 1.) for k, w in WEIGHTS.items()}
    groups = {f"S{i}": sum(v for k, v in items.items() if k.startswith(letter))
              for i, letter in enumerate("ABCDE", 1)}
    return {"S0": int(gate), "scores": groups, "items": items,
            "S3_raw": sum(raw[k]*w for k,w in WEIGHTS.items() if k.startswith("C")),
            "g_corr": g, "total_score": sum(groups.values())}
