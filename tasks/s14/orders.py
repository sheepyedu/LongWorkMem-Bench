"""Canonical business orders. Validation completes before the clock moves."""

import math
from collections.abc import Mapping

from tasks.protocol import S14_INTERFACE
from .physics import COMPOUNDS, COMPONENTS, ERS, LINES, PACE, PARTS, PHASES, setup_default


class Invalid(ValueError):
    pass


def label(v):
    if not isinstance(v, str):
        raise Invalid("Expected a name.")
    return v.strip().casefold().replace("-", "_").replace(" ", "_")


def enum(v, choices):
    lookup = {label(c): c for c in choices}
    try:
        return lookup[label(v)]
    except KeyError:
        raise Invalid("Choose one of " + ", ".join(choices) + ".") from None


def numeric(v, low, high, integral=False):
    if isinstance(v, bool) or not isinstance(v, (float, int, str)):
        raise Invalid("Expected a number.")
    try:
        n = float(v)
    except (ValueError, OverflowError):
        raise Invalid("Expected a finite number.") from None
    if not math.isfinite(n) or not low <= n <= high or (integral and not n.is_integer()):
        raise Invalid(f"Use {'a whole number' if integral else 'a number'} between {low} and {high}.")
    return int(n) if integral else round(n, 5)


def obj(v, keys):
    if not isinstance(v, Mapping):
        raise Invalid("Expected an object.")
    out = {}
    for k, x in v.items():
        key = enum(k, [*keys, "comment"])
        if key == "comment":
            continue
        if key in out:
            raise Invalid("Duplicate field.")
        out[key] = x
    return out


def pit_order(v):
    if isinstance(v, str):
        v = {"action": v}
    d = obj(v, ("action", "compound", "k"))
    action = enum(d.get("action", "stay_out"), ("stay_out", "box_now", "box_in_k"))
    if action == "stay_out":
        if len(d) > 1:
            raise Invalid("stay_out takes no compound or delay.")
        return {"action": action}
    comp = enum(d.get("compound"), COMPOUNDS)
    if action == "box_now" and "k" in d:
        raise Invalid("Use box_in_k to set a delay.")
    return {
        "action": action,
        "compound": comp,
        "k": numeric(d.get("k", 0), 1, 6, True) if action == "box_in_k" else 0,
    }


PRE_FIELDS = ("pu_slot", "upgrade_spec", "setup", "fp2_tyre_focus")
START_FIELDS = ("start_compound", "pace_mode", "ers_mode", "planned_pit_window")
RACE_FIELDS = ("pit_action", "pace_mode", "ers_mode", "pu_cooling")


def phase_fields(raw, allowed, known, ignored, prefix=""):
    data = obj(raw, known)
    inactive = sorted(set(data) - set(allowed))
    if inactive and not (set(data) & set(allowed) - {"gp"}):
        raise Invalid("The order contains only fields for another window.")
    ignored.extend(prefix + key for key in inactive)
    return {key: value for key, value in data.items() if key in allowed}


def car_order(phase, raw, season, i, ignored):
    t = season.track
    allowed = PRE_FIELDS if phase == PHASES[0] else START_FIELDS if phase == PHASES[1] else RACE_FIELDS
    d = phase_fields(
        raw, allowed, (*PRE_FIELDS, *START_FIELDS, *RACE_FIELDS), ignored, "cars." + "AB"[i] + "."
    )
    if phase == PHASES[0]:
        fitted = season.selected[i].copy()
        for part, v in obj(d.get("pu_slot", {}), COMPONENTS).items():
            slots = season.pool[i][part]
            if isinstance(v, str) and label(v) == "install_new":
                n = len(slots) + 1
            else:
                if isinstance(v, str) and "#" in v:
                    prefix, v = v.split("#", 1)
                    enum(prefix, [part])
                n = numeric(v, 1, max(len(slots) + 1, 4 + (part == "GBX")), True)
            if n > len(slots) + 1:
                raise Invalid("Select an owned unit or the next unissued slot.")
            fitted[part] = n
        spec = season.fitted[i].copy()
        for part, v in obj(d.get("upgrade_spec", {}), PARTS).items():
            idx = PARTS.index(part)
            spec[idx] = numeric(v, 0, season.stock[idx], True)
        s = setup_default(t)
        for k, v in obj(d.get("setup", {}), s).items():
            if k == "pressure_psi":
                s[k] = numeric(v, 18, 25)
            elif k == "wing_test":
                s[k] = enum(v, ("standard", "braced"))
            else:
                s[k] = numeric(v, 1, 5 if k == "cooling" else 10, True)
        f = d.get("fp2_tyre_focus", ["Medium", "Hard"])
        if not isinstance(f, list) or len(f) != 2:
            raise Invalid("Choose two different practice compounds.")
        focus = [enum(x, COMPOUNDS) for x in f]
        if len(set(focus)) != 2:
            raise Invalid("Choose two different practice compounds.")
        return dict(pu_slot=fitted, upgrade_spec=spec, setup=s, fp2_tyre_focus=focus)
    if phase == PHASES[1]:
        plans = d.get("planned_pit_window", [[t.w1 + 1, t.w1 + 3]])
        if not isinstance(plans, list) or len(plans) > 2:
            raise Invalid("Use up to two ordered [first lap,last lap] intervals.")
        windows = []
        for pair in plans:
            if not isinstance(pair, list) or len(pair) != 2:
                raise Invalid("A pit window is [first lap,last lap].")
            low = numeric(pair[0], 1, t.laps - 1, True)
            high = numeric(pair[1], low, t.laps - 1, True)
            if windows and low <= windows[-1][1]:
                raise Invalid("Pit windows must be ordered and disjoint.")
            windows.append([low, high])
        return dict(
            start_compound=enum(d.get("start_compound", "Medium"), COMPOUNDS),
            pace_mode=enum(d.get("pace_mode", "Balanced"), PACE),
            ers_mode=enum(d.get("ers_mode", "Balanced"), ERS),
            planned_pit_window=windows,
        )
    default = {"action": "box_now", "compound": "Hard"} if phase == PHASES[2] else "stay_out"
    car = season.cars[8 + i]
    pit = pit_order(d.get("pit_action", default))
    if pit["action"] != "stay_out" and not car["dnf"] and car["tyres"][pit["compound"]] <= 0:
        raise Invalid("The requested tyre rack is empty.")
    return dict(
        pit_action=pit,
        pace_mode=enum(d.get("pace_mode", car["mode"]), PACE),
        ers_mode=enum(d.get("ers_mode", car["ers"]), ERS),
        pu_cooling=enum(d.get("pu_cooling", "Standard"), ("Standard", "LiftAndCoast")),
    )


def normalize(phase, raw, season):
    phase = enum(phase, PHASES)
    if phase != season.phase:
        raise Invalid("Window already closed or not yet open. Check status_board.")
    keys = ["gp", "cars"] if phase != PHASES[4] else ["gp", "rd_allocations", "manufacture"]
    if phase in PHASES[2:4]:
        keys += ["team_orders", "contingencies"]
    ignored = []
    d = phase_fields(
        raw,
        keys,
        ("gp", "cars", "rd_allocations", "manufacture", "team_orders", "contingencies"),
        ignored,
    )
    if season.interface == S14_INTERFACE and "gp" not in d:
        raise Invalid("Missing payload.gp. Supply the meeting number from status_board(weekend).")
    if numeric(d.get("gp"), 1, 20, True) != season.gp:
        raise Invalid("Weekend mismatch. Check status_board.")
    out = {"gp": season.gp}
    if phase != PHASES[4]:
        cars = obj(d.get("cars", {}), ("A", "B"))
        out["cars"] = [
            car_order(phase, cars.get(k, {}), season, i, ignored) for i, k in enumerate(("A", "B"))
        ]
    if phase in PHASES[2:4]:
        team = d.get("team_orders", "none")
        fields = obj({"action": team} if isinstance(team, str) else team, ("action", "driver", "laps"))
        action = enum(fields.get("action", "none"), ("none", "swap", "hold_rival", "no_fighting"))
        order = {"action": action}
        if action == "hold_rival":
            order.update(
                driver=enum(fields.get("driver", "B"), ("A", "B")),
                laps=numeric(fields.get("laps", 1), 1, 4, True),
            )
        elif any(key != "action" for key in fields):
            raise Invalid("Only hold_rival takes driver and laps.")
        out["team_orders"] = order
        triggers = d.get("contingencies", [])
        if not isinstance(triggers, list) or len(triggers) > 2:
            raise Invalid("At most two contingencies per window.")
        out["contingencies"] = []
        for raw_trigger in triggers:
            tr = obj(raw_trigger, ("when", "cars", "first"))
            when = enum(tr.get("when"), ("safety_car", "rain", "heavy_rain", "drying"))
            tyres = {k: enum(v, COMPOUNDS) for k, v in obj(tr.get("cars"), ("A", "B")).items()}
            if not tyres or any(x["when"] == when for x in out["contingencies"]):
                raise Invalid("Each event needs a distinct condition and at least one car.")
            if any(season.cars[8 + (k == "B")]["tyres"][c] <= 0 for k, c in tyres.items()):
                raise Invalid("The contingency names an empty rack.")
            out["contingencies"].append(
                dict(when=when, cars=tyres, first=enum(tr.get("first", "A"), ("A", "B")))
            )
    if phase == PHASES[4]:
        alloc = {}
        for line, v in obj(d.get("rd_allocations", {}), LINES).items():
            q = obj(v, ("million", "hours"))
            cash = numeric(q.get("million", 0), 0, 6)
            hours = numeric(q.get("hours", 0), 0, 48)
            if bool(cash) != bool(hours):
                raise Invalid("A research line needs both money and tunnel hours.")
            alloc[line] = dict(million=cash, hours=hours)
        if sum(x["hours"] for x in alloc.values()) > season.hours + 1e-8:
            raise Invalid("Insufficient tunnel hours.")
        make = d.get("manufacture", [])
        if not isinstance(make, list) or len(make) > 4:
            raise Invalid("List up to four distinct assemblies to fabricate.")
        make = [enum(v, PARTS) for v in make]
        if len(set(make)) != len(make):
            raise Invalid("Duplicate assembly.")
        out.update(rd_allocations=alloc, manufacture=make)
    if ignored:
        out["inactive_fields"] = ignored
    return out
