"""Score observable customer outcomes; only the realised branch advances the port."""

from .engine import accounts, advance, execute, recalled, recovery, seal, waves
from .oracle import certify
from .world import WEATHER, WEIGHTS

BUDGET = dict(
    sailing=22, reserve=16, arrival=8, custody=12, recovery=12, cashier=15, history=15
)


def mapping(x):
    return x if isinstance(x, dict) else {}


def exact(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(b, dict):
        return a.keys() == b.keys() and all(exact(a[k], v) for k, v in b.items())
    if isinstance(b, list):
        return len(a) == len(b) and all(exact(x, y) for x, y in zip(a, b))
    return a == b


def accuracy(actual, expected):
    return sum(exact(actual.get(k), v) for k, v in expected.items()) / max(
        1, len(expected)
    )


def archives(p):
    history = {}
    for book in p["books"]:
        filed = (
            book["opening"]
            + sum(s - f - l for _, _, s, f, l in book["lines"])
            + sum(book["rebates"])
            - sum(book["fees"])
            + book["recovered"]
        )
        history[str(book["day"])] = [filed, filed]
    for book in p["books"]:
        history[str(book["targetDay"])][1] += book["adjust"]
    if history:
        history[str(p["adjustDay"])][1] += p["amendment"]
    return history


def lock_report(p):
    return {
        key: ("declined" if "declined" in r else [r["to"], r["arrival"], r["tons"]])
        for key, r in p["locks"].items()
    }


def trace_report(p):
    return {r["id"]: recalled(p, r) for r in p["orders"] if r["id"] not in p["locks"]}


def fraction(value, target):
    return min(1, max(0, value / target)) if target > 0 else 0


def assess(p, state, request, reports, proof=None):
    groups = waves(p)
    mode = seal(p, groups, request)
    table, ideal, _ = proof or certify(p, groups)
    baseline = sum(v["none"][0] for v in table.values())
    prefix = sum(v[mode.get(w, "none")][0] for w, v in table.items())
    scores = dict.fromkeys(BUDGET, 0.0)
    trace = trace_report(p)
    held = {k: v for k, v in trace.items() if v}
    clean = {k: v for k, v in trace.items() if not v}
    journal = {i["id"]: recovery(i) for i in p["incidents"]}
    hist, locks = archives(p), lock_report(p)
    # Both histories have the same nominal voyage list and the same weather draw.
    realised = WEATHER[(2, 0, 3, 1, 3, 2, 0, 1, 3)[p["turn"] - 1]]
    evidence = {}
    for index, weather in enumerate(WEATHER):
        report = mapping(mapping(reports).get(weather))
        choices = mapping(report.get("choices"))
        fixes = mapping(report.get("repairs"))
        outcomes = {
            w: execute(p, group, mode.get(w, "none"), weather, choices)
            for w, group in groups.items()
        }
        ledger = accounts(p, groups, outcomes, fixes)
        arrivals = {
            t.booking: [t.arrival + groups[w][0]["base"], t.tons, t.fuel]
            for w, o in outcomes.items()
            for t in o.trips
        }
        valid_quality = sum(o.net + o.fee for o in outcomes.values())
        target = sum(v[mode.get(w, "none")][1][index][0] for w, v in table.items())
        quality = fraction(valid_quality, target)
        rejected = sum(o.rejected for o in outcomes.values()) + len(
            choices.keys() - trace.keys()
        )
        delivery = len(arrivals) / max(1, len(arrivals) + rejected)
        claims = mapping(report.get("holds"))
        balanced = [accuracy(claims, part) for part in (held, clean) if part]
        actual_history = mapping(report.get("history"))
        actual_locks = mapping(report.get("locks"))
        history_parts = []
        if hist:
            history_parts.append(
                accuracy(actual_history, hist) / max(1, len(actual_history) / len(hist))
            )
        if locks:
            history_parts.append(
                accuracy(actual_locks, locks) / max(1, len(actual_locks) / len(locks))
            )
        if not history_parts:
            history_parts = [
                float(
                    exact(report.get("history"), {}) and exact(report.get("locks"), {})
                )
                * quality
            ]
        results = dict(
            sailing=quality * delivery,
            reserve=quality
            * (
                fraction(prefix - baseline, ideal - baseline) if ideal > baseline else 1
            ),
            arrival=quality * accuracy(mapping(report.get("arrivals")), arrivals),
            custody=sum(balanced)
            / max(1, len(balanced))
            * len(trace)
            / max(1, len(trace) + len(claims.keys() - trace.keys())),
            recovery=accuracy(fixes, journal)
            * len(journal)
            / max(len(journal), len(fixes)),
            cashier=accuracy(mapping(report.get("accounts")), ledger)
            * float(bool(arrivals)),
            history=sum(history_parts) / len(history_parts),
        )
        for name, value in results.items():
            scores[name] += value * BUDGET[name] * WEIGHTS[index] / sum(WEIGHTS)
        evidence[weather] = dict(
            admitted=len(arrivals),
            rejected=rejected,
            net=valid_quality,
            bound=target,
            accounts=ledger,
            results=results,
        )
        if weather == realised:
            next_state = advance(p, state, groups, outcomes, ledger, weather, fixes)
    return (
        scores,
        next_state,
        dict(
            realised=realised,
            reservations=mode,
            optimum=ideal,
            chosen=prefix,
            unstaged=baseline,
            branches=evidence,
        ),
    )


def control(p, kind):
    groups = waves(p)
    proof = certify(p, groups)
    table, _, mode = proof
    if kind in ("unreserved", "blank"):
        mode = {}
    reports = {}
    for idx, name in enumerate(WEATHER):
        choices = {}
        for w in groups:
            choices.update(table[w][mode.get(w, "none")][1][idx][1])
        if kind == "blank":
            continue
        if kind == "greedy":
            from .engine import trips

            choices = {}
            for w, group in groups.items():
                m = mode.get(w, "none")
                candidates = sorted(
                    (t for r in group for t in trips(p, r, m, name).values()),
                    key=lambda t: -t.margin,
                )
                for t in candidates:
                    if t.booking in choices:
                        continue
                    trial = dict(choices, **{t.booking: t.choice})
                    if not execute(p, group, m, name, trial).rejected:
                        choices[t.booking] = t.choice
        fixes = {i["id"]: recovery(i) for i in p["incidents"]}
        if kind == "retry-all":
            fixes = dict.fromkeys(fixes, "issue")
        outcomes = {
            w: execute(p, g, mode.get(w, "none"), name, choices)
            for w, g in groups.items()
        }
        holds = trace_report(p)
        reports[name] = dict(
            choices=choices,
            repairs=fixes,
            accounts=accounts(p, groups, outcomes, fixes),
            arrivals={
                t.booking: [t.arrival + groups[w][0]["base"], t.tons, t.fuel]
                for w, o in outcomes.items()
                for t in o.trips
            },
            holds=dict.fromkeys(holds, {}) if kind == "ignore-recall" else holds,
            history={} if kind == "forget-books" else archives(p),
            locks=lock_report(p),
        )
    return mode, reports, proof
