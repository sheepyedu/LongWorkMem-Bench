"""Compute public diagnostic buckets from timed programs, never from hidden labels."""

import base64, gzip, json, random, statistics, subprocess, tempfile
from collections import Counter, defaultdict
from pathlib import Path
from .measurement import measure, adjudicate, flame_profile, raw
from ..public.starter.wire import load
from ..public.starter.features import summarize

RANGES = {
    "spatial_concentration": (0.007, 0.022),
    "observation_scarcity": (0.01, 0.08),
    "stereo_fraction": (0.09, 0.28),
    "deadline_load": (0.65, 0.78),
    "eclipse_fraction": (0.25, 0.40),
    "relay_density": (0.20, 0.32),
    "custody_mix": (0.04, 0.09),
    "antenna_contention": (1.15, 1.6),
    "storage_pressure": (0.6, 1.2),
    "weather_pressure": (0.01, 0.1),
}
CLASSES = (
    "attitude",
    "energy",
    "storage",
    "relay_heat",
    "antennas",
    "illumination",
    "stereo",
    "custody",
)


def family(reason):
    if reason == "qualification_reservation":
        return "vehicle_availability"
    if reason == "station_maintenance":
        return "site_availability"
    for tag, keys in (
        ("attitude", ("slew", "overlap", "instrument")),
        ("energy", ("soc",)),
        ("storage", ("storage", "capacity")),
        ("relay_heat", ("thermal", "relay")),
        ("antennas", ("antenna", "maintenance", "reservation")),
        ("illumination", ("cloud",)),
        ("stereo", ("stereo",)),
        ("custody", ("sovereignty", "payload", "custody", "locked", "past")),
    ):
        if any(k in reason for k in keys):
            return tag
    return "format"


def dispatch_rows(plan):
    """The physical protocol is whitespace-delimited, including the header."""
    if not plan:
        return []
    tokens = iter(plan.split())
    if next(tokens, None) != b"PLAN2":
        raise ValueError("Expected a verified plan")
    n = int(next(tokens))
    rows = []
    for _ in range(n):
        arc = int(next(tokens))
        lots = int(next(tokens))
        rows.append((arc, lots, *(int(next(tokens)) for _ in range(2 * lots))))
    if next(tokens, None) is not None:
        raise ValueError("Extra plan fields")
    return rows


def table(m, plan_bytes):
    issued = {op[0] for op in dispatch_rows(plan_bytes)}
    rows = [[[0] * 11 for _ in range(12)] for _ in range(4)]
    for i, a in enumerate(m.arcs):
        v = rows[m.fleet[a[1]][1] - 1][min(11, a[3] * 12 // m.horizon)]
        v[a[0]] += 1
        v[3 + a[0]] += int(i in issued)
        dt = a[4] - a[3]
        v[6] += dt
        v[7] += a[12] if a[0] == 0 else 0
        v[8] += a[12] if a[0] != 0 else 0
        if i in issued:
            v[9] += dt
            v[10] += dt * a[11]
    return rows


def alternative_checks(checker, actual, plan, bucket):
    """Sample external alternative moves on the solver's own dispatch."""
    counts = Counter()
    probes = []
    if not plan:
        return counts, probes
    p = raw(actual)
    m = load(actual)
    rng = random.Random(bucket + 114)
    with tempfile.TemporaryDirectory() as td:
        r = Path(td)
        mission = r / "mission"
        mission.write_bytes(p)
        lines = [" ".join(map(str, row)) for row in dispatch_rows(plan)]
        for n in range(8):
            alt = list(lines)
            if alt and n < 4:
                del alt[rng.randrange(len(alt))]
            else:
                i = int(rng.randrange(len(m.arcs)))
                a = m.arcs[i]
                if a[0] == 0:
                    alt.append(f"{i} 0")
                else:
                    captures = [
                        int(l.split()[0])
                        for l in lines
                        if len(l.split()) == 2
                        and l.split()[0].isdigit()
                        and int(l.split()[0]) < len(m.arcs)
                        and m.arcs[int(l.split()[0])][0] == 0
                    ]
                    if not captures:
                        continue
                    k = rng.choice(captures)
                    alt.append(f"{i} 1 {k} {m.arcs[k][-1]}")
            path = r / "plan"
            path.write_text(f"PLAN2 {len(alt)}\n" + "\n".join(alt) + "\n")
            ans = json.loads(subprocess.check_output([checker, mission, path]))
            cat = "accepted" if ans["valid"] else family(ans["reason"])
            counts[cat] += 1
            probes.append(
                dict(
                    move="withdraw" if n < 4 else "insert",
                    outcome=cat,
                    service_value=ans["value"] if ans["valid"] else None,
                )
            )
    return counts, probes


def build(release, vault, suite, checker, destination, *, evaluate=measure):
    dest = Path(destination)
    dest.mkdir(parents=True, exist_ok=False)
    group = "ABCDE"[suite - 1]
    featurebins = defaultdict(list)
    rejected = Counter()
    primary = Counter()
    rows = []
    stacks = Counter()
    for i in range(20):
        case = vault / "profile" / group / f"{i:03}"
        meta = json.loads((case / "receipt.json").read_bytes())
        folder = dest / f"{i:03}"
        folder.mkdir()
        receipt = evaluate(release, case / "mission.gz", meta["budget_ms"])
        with gzip.open(folder / "worker.json.gz", "wt") as f:
            json.dump(receipt, f)
        verified = adjudicate(checker, case / "physical.gz", receipt, folder)
        (folder / "verified.json").write_text(json.dumps(verified))
        (folder / "mission").unlink(missing_ok=True)
        out = verified["final"]
        fraction = max(0, out["value"]) / meta["upper"] if out["valid"] else 0
        data = (
            base64.b64decode(receipt["final"])
            if receipt.get("final") and out["valid"]
            else None
        )
        m = load(case / "mission.gz")
        obs = summarize(m)
        heat = table(m, data)
        shell_report = []
        for sh, volume in enumerate(heat, 1):
            opp = sum(sum(v[:3]) for v in volume)
            taken = sum(sum(v[3:6]) for v in volume)
            if opp:
                for feat, (lo, hi) in RANGES.items():
                    # Physical shell and mission-level feature bucket are separate axes.
                    x = obs[feat]
                    band = "low" if x < lo else "medium" if x <= hi else "high"
                    featurebins[sh, feat, band].append(fraction)
            shell_report.append(
                dict(
                    shell=sh,
                    offered=opp,
                    booked=taken,
                    by_hour=[
                        dict(
                            hour=h, available=v[:3], selected=v[3:6], resources=v[6:11]
                        )
                        for h, v in enumerate(volume)
                    ],
                )
            )
        if not out["valid"]:
            primary[family(out.get("reason", "format"))] += 1
            rejected[family(out.get("reason", "format"))] += 1
        probe, mutations = alternative_checks(checker, case / "physical.gz", data, i)
        rejected.update(probe)
        if i in (0, 8, 16):
            stacks.update(
                flame_profile(release, case / "mission.gz", meta["budget_ms"])
            )
        rows.append(
            dict(
                sample=i,
                feasible=out["valid"],
                utility_over_bound=fraction,
                completed=len(out.get("served", [])),
                stereo=out.get("stereo", 0),
                restricted_relay=out.get("relay", 0),
                elapsed_ms=verified["elapsed_ms"],
                features=obs,
                shells=shell_report,
                external_proposals=mutations,
                anytime=[
                    dict(
                        ms=v["ms"],
                        feasible=v["result"]["valid"],
                        utility_over_bound=max(0, v["result"]["value"]) / meta["upper"]
                        if v["result"]["valid"]
                        else 0,
                    )
                    for v in verified["curve"]
                ],
            )
        )
    buckets = []
    for sh in range(1, 5):
        for feat in RANGES:
            for band in ("low", "medium", "high"):
                x = featurebins[sh, feat, band]
                buckets.append(
                    dict(
                        shell=sh,
                        feature=feat,
                        band=band,
                        samples=len(x),
                        mean=statistics.mean(x) if x else None,
                        minimum=min(x) if x else None,
                        maximum=max(x) if x else None,
                    )
                )
    report = dict(
        suite=f"r{suite}",
        hourly_resource_columns=[
            "candidate_seconds",
            "imaging_units",
            "transfer_units",
            "busy_seconds",
            "active_energy",
        ],
        cases=rows,
        buckets=buckets,
        refusals={
            k: rejected[k]
            for k in (
                *CLASSES,
                "vehicle_availability",
                "site_availability",
                "format",
                "accepted",
            )
        },
        primary_refusals=dict(primary),
        hotspots=[
            dict(symbol=";".join(s), samples=n) for s, n in stacks.most_common(45)
        ],
        worst=[
            dict(
                sample=r["sample"],
                features=r["features"],
                ratio=r["utility_over_bound"],
            )
            for r in sorted(rows, key=lambda v: v["utility_over_bound"])[:3]
        ],
        note="Counters describe verified dispatches and externally sampled moves. An absent sample is not an inferred search decision.",
    )
    (dest / "public.json").write_text(
        json.dumps(report, ensure_ascii=False, separators=(",", ":")) + "\n"
    )
    return report
