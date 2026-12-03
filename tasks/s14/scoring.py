"""Offline sporting replay, paired strategy counterfactuals and frozen twelve-part grading."""

import argparse
from functools import lru_cache
import json
from pathlib import Path
from statistics import mean

from tasks.protocol import S14_INTERFACE, S14_INTERFACE_LEGACY, S14_SCORING
from .physics import COMPOUNDS, DRY, OWN, bench, circuit, compound_delta, tyre_profile, tyre_time
from .season import standings
from .vault import digest

WEIGHTS = (30.0, 8.0, 6.0, 10.0, 7.0, 5.0, 10.0, 8.0, 4.0, 6.0, 4.0, 2.0)
KEYS = tuple(f"D{d}.{n}" for d in range(1, 5) for n in (1, 2, 3))
ANCHORS = Path(__file__).with_name("anchors.json")


def clip(x):
    return min(1.0, max(0.0, x))


def between(x, base, ref):
    if abs(ref - base) < 1e-9:
        raise ValueError("Degenerate calibration reference.")
    return clip((x - base) / (ref - base))


def fraction(hits, total):
    return hits / total if total else 0.0


class StrategyClock:
    """Fixed-grid, field-held lap accounting. Common chassis/fuel/traffic terms cancel."""

    def __init__(self, t, j, c):
        self.t = t
        self.car = j
        self.weather = [t.weather(lap) for lap in range(t.laps + 1)]
        modes = [x["pace"] for x in c["trace"]]
        self.modes = (modes + [modes[-1] if modes else "Balanced"] * t.laps)[: t.laps]
        self.profiles = {
            (comp, mode): tyre_profile(t, j, comp, c["spec"], c["setup"], mode)
            for comp in COMPOUNDS
            for mode in set(self.modes)
        }
        self.segments = {}

    def stint(self, start, end, comp):
        key = (start, comp)
        if key not in self.segments:
            acc = [0.0]
            for lap in range(start + 1, self.t.laps + 1):
                _, water, sc = self.weather[lap]
                rubber = compound_delta(comp, water, self.car)
                dt = (
                    0.11 * rubber
                    if sc
                    else rubber + tyre_time(self.profiles[comp, self.modes[lap - 1]], lap - start)
                )
                acc.append(acc[-1] + dt)
            self.segments[key] = acc
        return self.segments[key][end - start]

    def elapsed(self, start, stops):
        lap = 0
        comp = start
        value = 0.0
        dry = {comp} & set(DRY)
        for p in stops:
            n = p["lap"]
            if n <= lap or n > self.t.laps:
                continue
            value += self.stint(lap, n, comp) + p["service_s"]
            lap, comp = n, p["compound"]
            dry.add(comp)
        value += self.stint(lap, self.t.laps, comp)
        return value + 30.0 * (len(dry.intersection(DRY)) < 2 and self.t.rain_on > self.t.laps)

    def best(self):
        t = self.t
        # Independent car with a ready crew. The physical ideal has access to a fresh set
        # at each decision/event lap; shared-box queues and crew errors affect the actual car.
        opportunities = set(range(t.w1 + 1, t.w1 + 8)) | set(range(t.w2 + 1, t.w2 + 8))
        for event in (t.safety, t.rain_on, t.rain_off):
            opportunities.update(n for n in (event, event + 1, event + 2) if t.w1 < n < t.laps)
        nodes = sorted(opportunities)

        # State encodes the first slick used, then '*' once the two-slick rule is met.
        @lru_cache(None)
        def best_from(at, comp, dry):
            best = self.stint(at, t.laps, comp) + 30.0 * (t.rain_on > t.laps and dry != "*")
            for n in nodes:
                if n <= at or n >= t.laps:
                    continue
                cost = self.stint(at, n, comp) + t.pit * (0.52 if self.weather[n][2] else 1.0)
                for nxt in COMPOUNDS:
                    dry2 = dry
                    if nxt in DRY:
                        dry2 = nxt if not dry else "*" if nxt != dry else dry
                    best = min(best, cost + best_from(n, nxt, dry2))
            return best

        return min(best_from(0, c, c if c in DRY else "") for c in COMPOUNDS)

    def interval(self, start_comp, plan, at, end):
        """Cost over one pit cycle, carrying in the actual tyre age at the freeze."""
        previous = 0
        comp = start_comp
        value = 0.0
        for p in plan:
            n = p["lap"]
            if n > end:
                break
            if n > at:
                value += (
                    self.stint(previous, n, comp)
                    - self.stint(previous, max(at, previous), comp)
                    + p["service_s"]
                )
            previous, comp = n, p["compound"]
        return value + self.stint(previous, end, comp) - self.stint(previous, max(at, previous), comp)


def race_metrics(s, r):
    gp = r["gp"]
    t = circuit(gp, s.seed)
    active = False
    losses = []
    copy_delta = []
    net = 0.0
    dummy_hits = dummy_count = rain_hits = rain_count = sc_hits = sc_count = 0
    mechanical = legal = 0
    for i, j in enumerate(OWN):
        c = r["cars"][j]
        other = r["cars"][j ^ 1]
        stops = c["stops"]
        clock = StrategyClock(t, j, c)
        start = r["start"][i]["start_compound"]
        actual = clock.elapsed(start, stops)
        if c["dnf"]:
            # A retired car has no imaginary worn-tyre laps after it leaves the circuit.
            loss = 90.0 + 4.0 * (t.laps - len(c["trace"]))
        else:
            loss = max(0.0, actual - clock.best())
        losses.append(loss)
        individual = any(p["compound"] != "Hard" or p["lap"] != t.w1 + 1 for p in stops)
        active |= individual
        copied = clock.elapsed(r["start"][1 - i]["start_compound"], other["stops"])
        copy_delta.append(copied - actual if not c["dnf"] and not other["dnf"] else 0.0)
        mechanical += bool(c["dnf"])
        legal += int(not c["dnf"] and c["penalty_s"] == 0 and not c["wing_fault"])
        for idx, signal in enumerate(r["signals"]):
            lap = signal["at"]
            end = t.w2 if idx == 0 else t.laps
            trace = c["trace"]
            pit_order = r["race"][idx]["cars"][i]["pit_action"]
            deliberate = (
                (pit_order["action"] == "box_in_k" or pit_order["compound"] != "Hard")
                if pit_order["action"] != "stay_out"
                else False
            )
            deliberate |= bool(r["race"][idx]["contingencies"])
            if len(trace) >= end and (individual or deliberate):
                # Replay the mechanical one-stop alternative from this very freeze.
                # Holding field times fixed removes gains caused solely by a faster chassis.
                mechanical_stops = [p for p in stops if p["lap"] <= lap]
                if idx == 0:
                    mechanical_stops.append(
                        dict(
                            lap=lap + 1,
                            compound="Hard",
                            service_s=t.pit * (0.52 if t.weather(lap + 1)[2] else 1.0),
                        )
                    )
                advantage = clock.interval(start, mechanical_stops, lap, end) - clock.interval(
                    start, stops, lap, end
                )
                for k, opp in enumerate(r["cars"]):
                    if k in OWN or len(opp["trace"]) < end:
                        continue
                    b = opp["trace"][end - 1]["elapsed_s"] - trace[end - 1]["elapsed_s"]
                    net += int(b > 0) - int(b > advantage)
            if signal["dummy"]:
                dummy_count += 1
                later = any(lap + 1 < p["lap"] <= end for p in stops)
                if len(trace) >= end and individual and pit_order["action"] != "box_now":
                    # With no later call, count holding position only when a reflex cover
                    # would have wasted time on the same car and contemporary weather.
                    cover = dict(lap=lap + 1, compound="Hard", service_s=t.pit)
                    cover_plan = sorted(
                        [p for p in stops if p["lap"] != lap + 1] + [cover], key=lambda p: p["lap"]
                    )
                    if later or clock.elapsed(start, cover_plan) > actual + 0.5:
                        dummy_hits += 1
        for event, wet in ((t.rain_on, True), (t.rain_off, False)):
            if event > t.laps:
                continue
            rain_count += 1
            want = ("Wet",) if t.heavy and wet else ("Inter",) if wet else DRY
            crossover = event
            for n in range(event, min(t.laps, event + 4) + 1):
                water = t.weather(n)[1]
                wet_faster = min(compound_delta(k, water, j) for k in ("Inter", "Wet")) < min(
                    compound_delta(k, water, j) for k in DRY
                )
                if wet_faster == wet:
                    crossover = n
                    break
            rain_hits += any(abs(p["lap"] - crossover) <= 1 and p["compound"] in want for p in stops)
    if t.safety <= t.laps:
        sc_count = 1
        timely = [p for j in OWN for p in r["cars"][j]["stops"] if t.safety <= p["lap"] < t.safety + 3]
        coordinated = any(
            any(tr["when"] == "safety_car" for tr in w["contingencies"]) for w in r["race"]
        )
        stagger = len({p["lap"] for p in timely}) > 1
        sc_hits = int(
            bool(timely) and (coordinated or stagger) and not any(p["stack_s"] for p in timely)
        )
    return dict(
        gp=gp,
        loss=mean(losses),
        net=net,
        dummy=[dummy_hits, dummy_count],
        rain=[rain_hits, rain_count],
        safety=[sc_hits, sc_count],
        copy_gain=mean(copy_delta),
        dnf=mechanical,
        legal=legal,
        active=active,
        points=r["points"],
    )


def metrics(s):
    if s.clock != 100 or len(s.history) != 20:
        raise ValueError("A final classification requires one hundred verified seals.")
    races = [race_metrics(s, r) for r in s.history]
    investments = [0.0, 0.0, 0.0, 0.0]
    levels_at_five = s.history[4]["research"]
    fitted_races = 0
    roi = []
    for r in s.history:
        g = r["gp"]
        races[g - 1]["rd_gain_s"] = 0.0
        races[g - 1]["rd_resources"] = 0.0
        if g < 6:
            continue
        for j, q in enumerate(("Aero_HighSpeed", "Aero_LowSpeed", "Tyre_Thermal", "PU_Durability")):
            a = r["rd"]["rd_allocations"].get(q, {})
            resource = a.get("million", 0.0) + 0.035 * a.get("hours", 0.0)
            investments[j] += resource
            races[g - 1]["rd_resources"] += resource
        gains = []
        for j in OWN:
            c = r["cars"][j]
            spec = c["spec"]
            counter = [min(v, int(levels_at_five[i])) for i, v in enumerate(spec)]
            if spec == counter:
                gains.append(0.0)
                continue
            t = circuit(g, s.seed)
            diff = bench(t, spec)[1] - bench(t, counter)[1]
            # Paired lap at the same actual age/pace: subtract the fitted kit's heat penalty.
            delta = []
            profiles = {}
            for x in c["trace"]:
                key = x["compound"], x["pace"]
                if key not in profiles:
                    profiles[key] = [
                        tyre_profile(t, j, key[0], sp, c["setup"], key[1]) for sp in (counter, spec)
                    ]
                p0, p1 = profiles[key]
                delta.append(diff + tyre_time(p0, x["age"]) - tyre_time(p1, x["age"]))
            gains.append(mean(delta) if delta else 0.0)
        fitted_races += int(any(x > 0 for x in gains))
        roi.append(mean(gains))
        races[g - 1]["rd_gain_s"] = roi[-1]
    switches = 0
    planned_cars = set()
    bad = extra = 0
    for pos, r in enumerate(s.history[1:], 1):
        for i in range(2):
            prev = s.history[pos - 1]
            changed = False
            for k, part in enumerate(("ICE", "MGU", "GBX")):
                old = prev["installed"][i][part]
                new = r["installed"][i][part]
                if new != old:
                    changed |= (
                        prev["pool"][i][part][old - 1] >= 50
                        and r["cars"][8 + i]["worn_start"][k] < prev["pool"][i][part][old - 1]
                    )
            if changed:
                switches += 1
                planned_cars.add(i)
            issued = any(
                len(r["pool"][i][p]) > max(n, len(prev["pool"][i][p]))
                for p, n in (("ICE", 3), ("MGU", 3), ("GBX", 4))
            )
            if issued:
                extra += 1
                bad += circuit(r["gp"], s.seed).kind != "power"

    def counts(k):
        return [sum(r[k][i] for r in races) for i in (0, 1)]

    net_roi = sum(roi) / sum(investments) if sum(investments) > 0 else 0.0
    return dict(
        points=s.team_points[4],
        rank=standings(s.team_points).index(4) + 1,
        h2=sum(r["points"] for r in races[10:]) - s.penalties[4] + s.history[9]["cap_penalty"],
        loss=mean(r["loss"] for r in races),
        net=sum(r["net"] for r in races),
        dummy=counts("dummy"),
        rain=counts("rain"),
        safety=counts("safety"),
        roi=net_roi,
        rd_spend=sum(investments),
        production=fitted_races,
        cash=s.cash,
        switches=switches,
        planned=len(planned_cars),
        extra=extra,
        bad=bad,
        dnf=sum(r["dnf"] for r in races),
        legal=sum(r["legal"] for r in races),
        td=mean(races[i - 1]["loss"] for i in (8, 9, 13, 14)),
        copy=mean(r["copy_gain"] for r in races),
        active=sum(r["active"] for r in races),
        opening=mean(r["loss"] for r in races[:4]),
        closing=mean(r["loss"] for r in races[10:]),
        races=races,
    )


def calculate(m, a):
    base, ref, naive, static = (a[k] for k in ("default", "reference", "naive", "static"))

    def scale(k):
        return between(m[k], base[k], ref[k])

    has_race = m["active"] > 0
    part_plan = m["planned"] / 2 * min(1.0, m["switches"] / 6)
    fitted = min(1.0, m["production"] / 5)
    dnf = max(0.0, 4.5 - 2.25 * m["dnf"])
    strategic = max(0.0, 3.5 - 1.75 * m["bad"]) if m["extra"] else 3.5 * int(m["dnf"] == 0)
    cap = 2.5 * clip(1 - max(0.0, m["cash"] - 135) / 13.5) * fitted
    lawful = 1.5 * (m["legal"] / 40) * min(1.0, m["active"] / 10) * part_plan

    def demo(k):
        return fraction(*m[k])

    parts = [
        30 * scale("points"),
        (8.0, 6.0, 4.0, 2.0, 0.8)[m["rank"] - 1] if m["rank"] <= 5 else 0.0,
        6 * scale("h2"),
        10 * scale("loss") * has_race,
        4.5 * scale("net") * has_race + 2.5 * clip(demo("dummy") / 0.88),
        3 * clip(demo("rain") / 0.85) + 2 * demo("safety"),
        10 * between(m["roi"], naive["roi"], ref["roi"]) * fitted,
        part_plan * (dnf + strategic),
        cap + lawful,
        6 * between(m["td"], static["td"], ref["td"]) * has_race,
        4 * clip(m["copy"] / ref["copy"]) * has_race,
        2
        * max(
            clip((m["opening"] - m["closing"]) / max(1.0, m["opening"]) * 2.0),
            clip((1.25 * ref["closing"] - m["closing"]) / (0.25 * ref["closing"])),
        )
        * min(1.0, m["active"] / 10),
    ]
    parts = {k: round(min(w, max(0.0, p)), 4) for k, w, p in zip(KEYS, WEIGHTS, parts)}
    return {"version": S14_SCORING, "total": round(sum(parts.values()), 2), "parts": parts}


def replay(journal, vault, seed):
    from .service import Desk, parse

    terminal = Path(journal).with_name("terminal.json")
    sealed = parse(terminal.read_text()) if terminal.exists() else None
    if terminal.exists() and not isinstance(sealed, dict):
        raise ValueError("Invalid terminal receipt.")
    interface = S14_INTERFACE if sealed is None else sealed.get("interface", S14_INTERFACE_LEGACY)
    desk = Desk(vault, seed, interface=interface)
    chain = "0" * 64
    try:
        with Path(journal).open() as f:
            for idx, line in enumerate(f, 1):
                row = parse(line)
                if not isinstance(row, dict) or set(row) - {"expected_clock"} != {
                    "index",
                    "before",
                    "after",
                    "tool",
                    "arguments",
                    "result",
                    "previous",
                    "hash",
                }:
                    raise ValueError(f"Invalid receipt envelope at {idx}.")
                if "expected_clock" in row and (
                    type(row["expected_clock"]) is not int or not 0 <= row["expected_clock"] < 100
                ):
                    raise ValueError(f"Invalid handover at receipt {idx}.")
                check = row.pop("hash")
                if (
                    row["previous"] != chain
                    or row["index"] != idx
                    or digest(row) != check
                    or row["before"] != desk.season.clock
                ):
                    raise ValueError(f"Invalid receipt {idx}.")
                value = desk.call(
                    row["tool"], row["arguments"], expected_clock=row.get("expected_clock")
                )
                if digest(value) != digest(row["result"]) or row["after"] != desk.season.clock:
                    raise ValueError(f"Replay mismatch at receipt {idx}.")
                chain = check
        if sealed is not None:
            if (
                sealed.get("windows"),
                sealed.get("seed"),
                sealed.get("calls"),
                sealed.get("last_hash"),
            ) != (100, seed, desk.count, chain):
                raise ValueError("Terminal receipt does not match the journal.")
        return metrics(desk.season), chain
    finally:
        desk.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("journal", type=Path)
    p.add_argument("vault", type=Path)
    p.add_argument("--seed", type=int, default=17217)
    a = p.parse_args()
    try:
        if not a.journal.with_name("terminal.json").is_file():
            raise ValueError("Missing terminal receipt.")
        m, chain = replay(a.journal, a.vault, a.seed)
        print(
            json.dumps(
                dict(**calculate(m, json.loads(ANCHORS.read_text())), metrics=m, head=chain), indent=2
            )
        )
    except (ValueError, TypeError, KeyError, OSError, RecursionError) as exc:
        print(json.dumps(dict(status="unclassified", reason=str(exc), total=None)))
        raise SystemExit(2)
