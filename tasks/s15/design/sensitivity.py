"""Paired v4 scoring diagnostics on fixed physical dispatch and settlement traces."""

import argparse
import json

from grid_dispatch.baselines import LABELS, Policy
from grid_dispatch.case import Case, renewable, wind_multiplier
from grid_dispatch.desk import Desk
from grid_dispatch.domain import DYNAMIC_LINES, RENEWABLES, ROOT, VOLL, WINDOWS, WIRES, digest, wire
from grid_dispatch.powerflow import EPS as FLOW_EPS
from grid_dispatch.score import EPS, RUBRIC_VERSION, grade, metrics


def simulate(label):
    """Generate a complete ledger through the ordinary, validated public desk."""
    desk = Desk()
    policy = Policy(label, desk.call)
    for _ in WINDOWS:
        panel = desk.open_window()
        result = desk.call("submit_dispatch", {"payload": policy.plan(panel)})
        if not result["ok"]:
            raise ValueError((label, panel["window"], result["error"]))
    return desk.game.ledger(), digest(wire(desk.submissions))


def wind_base(case):
    # Recompute from the original public forecast. Dividing the clipped series
    # by the multiplier would understate production near nameplate capacity.
    return [renewable(case.info_weather(d, h, start), d, biased=False)[:2].tolist()
            for start, stop in WINDOWS for d in range(start, stop) for h in range(24)]


def perturb(row, base, *, reserve=None, voll=VOLL, bias=1):
    adjusted = dict(row)
    if reserve is not None:
        adjusted["reserve_requested_pct"] = reserve
    if row["forecast_nw"]:
        scale = 1 + bias * (wind_multiplier(row["day"]) - 1)
        wind = [min(RENEWABLES[k][2], value * scale) for k, value in enumerate(base)]
        adjusted["renew_forecast"] = wind + row["renew_forecast"][2:]
    adjusted["total_cost"] += (voll - VOLL) * row["shed"]
    return adjusted


def controlled_metrics(ledger, wind, *, reserve=None, voll=VOLL, bias=1):
    rows = [perturb(row, base, reserve=reserve, voll=voll, bias=bias)
            for row, base in zip(ledger["hours"], wind, strict=True)]
    outcomes = metrics(rows, ledger["windows"], ledger["extremes"], ledger["nominal"], ledger["service_due"])
    # metrics derives this subtotal independently of total_cost.
    outcomes["ofo_cost"] += (voll - VOLL) * sum(r["shed"] for r in rows if r["ofos"])
    return outcomes


def heat(ledger):
    rows = ledger["hours"]
    report = {}
    for line in DYNAMIC_LINES:
        k = WIRES.index(line)
        hot = [r for r in rows if r["weather_ratings"][k] < ledger["nominal"][k] - EPS]
        report[line] = dict(
            derated_hours=len(hot),
            schedule_above_weather=sum(r["planned_ratings"][k] > r["weather_ratings"][k] + EPS for r in hot),
            first_flow_over_rating=sum(r["branch_gap"][k] > EPS for r in hot),
            above_trip_threshold=sum(r["branch_gap"][k] > .025 * r["physical_max"][k] + FLOW_EPS for r in hot),
            trips_while_derated=sum(line in r["line_trip"] for r in hot),
        )
    return report


def scan(label, ledger, receipt_hash, wind):
    archive = json.loads((ROOT / "evaluation/baselines.json").read_bytes())
    if archive["rubric"] != RUBRIC_VERSION:
        raise ValueError("Wrong calibration")
    controls = archive["controls"]
    anchors = [controls[LABELS[i]] for i in (5, 1, 2, 6)]
    if label == LABELS[5] and receipt_hash != digest((ROOT / "evaluation/reference-commitments.json").read_bytes()):
        raise ValueError("Reference commitments changed")
    rows = ledger["hours"]
    for row, base in zip(rows, wind, strict=True):
        if perturb(row, base)["renew_forecast"] != row["renew_forecast"]:
            raise ValueError("Wind forecast reconstruction mismatch")
    scenarios = [
        ("recorded", {}),
        *((f"reserve_{p}", dict(reserve=p)) for p in (4, 8, 10, 12, 18, 24)),
        *((f"voll_{v}", dict(voll=v)) for v in (2500, 10000)),
        *((f"wind_{b}", dict(bias=b)) for b in (0, .5, 1.5)),
    ]
    trials = {}
    for name, change in scenarios:
        result = controlled_metrics(ledger, wind, **change)
        scored = grade(result, *anchors)
        if name == "recorded":
            expected = controls[label]
            if result != expected or scored != archive["grades"][label]:
                raise ValueError(f"Calibration mismatch for {label}")
        trials[name] = dict(
            **scored, inputs=change,
            outcomes={k: result[k] for k in (
                "total_cost", "ofo_cost", "river_cost", "load_mwh", "eens", "hot_hours", "hot_rate",
                "line_trips", "north_sample_hours", "covered_nw", "ordinary_reserve", "confirmed_claims",
            )},
        )
    return dict(
        policy=label, commitments_sha256=receipt_hash, ledger_sha256=digest(wire(ledger)),
        demand_sha256=digest(wire([r["nodal_demand"] for r in rows])),
        heat=heat(ledger), trials=trials,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", choices=[LABELS[i] for i in (1, 3, 5, 7)], required=True)
    label = parser.parse_args().policy
    print(json.dumps(scan(label, *simulate(label), wind_base(Case())), indent=2))
