"""Reproduce the final-season review against an extracted flash-02 archive."""

import argparse
import json
from pathlib import Path

from tasks.s14.physics import DRY, OWN, circuit, compound_delta
from tasks.s14.scoring import ANCHORS, StrategyClock, calculate, metrics, race_metrics, replay
from tasks.s14.season import Season
from tasks.s14.service import parse


def season_from_orders(run):
    terminal = parse((run / "terminal.json").read_text())
    season = Season(terminal["seed"], terminal["interface"])
    with (run / "calls.jsonl").open() as stream:
        for row in map(parse, stream):
            if row["tool"] == "submit_decision" and row["result"]["ok"]:
                args = row["arguments"]
                season.apply(args["window_type"], args["payload"])
    return season


def stack_checks(history):
    cases = []
    for race in history:
        cars = race["cars"]
        for j, car in enumerate(cars):
            teammate = cars[j ^ 1]
            other_stops = {p["lap"] for p in teammate["stops"]}
            for p in car["stops"]:
                lap = p["lap"]
                if not p["stack_s"] or lap not in other_stops:
                    continue
                if lap == 1:
                    gap = (race["grid"].index(j) - race["grid"].index(j ^ 1)) * 0.92
                else:
                    gap = car["trace"][lap - 2]["elapsed_s"] - teammate["trace"][lap - 2]["elapsed_s"]
                if gap >= 3.8:
                    cases.append(
                        dict(
                            gp=race["gp"],
                            lap=lap,
                            car=j,
                            player=j in OWN,
                            teammate_gap_s=round(gap, 3),
                            charged_s=p["stack_s"],
                        )
                    )
    return cases


def dummy_checks(season):
    cases = []
    for race in season.history:
        t = circuit(race["gp"], season.seed)
        for i, j in enumerate(OWN):
            car = race["cars"][j]
            stops = car["stops"]
            start = race["start"][i]["start_compound"]
            clock = StrategyClock(t, j, car)
            for idx, signal in enumerate(race["signals"]):
                at = signal["at"]
                end = t.w2 if idx == 0 else t.laps
                if (
                    not signal["dummy"]
                    or len(car["trace"]) < end
                    or race["race"][idx]["cars"][i]["pit_action"]["action"] == "box_now"
                    or not any(at + 1 < p["lap"] <= end for p in stops)
                ):
                    continue
                # Mirror the published cover counterfactual, isolating the 'later' branch.
                cover = dict(lap=at + 1, compound="Hard", service_s=t.pit)
                plan = sorted([p for p in stops if p["lap"] != at + 1] + [cover], key=lambda p: p["lap"])
                delta = clock.elapsed(start, plan) - clock.elapsed(start, stops)
                if delta < 0:
                    cases.append(
                        dict(gp=t.gp, window=idx + 3, car=j, cover_minus_actual_s=round(delta, 3))
                    )
    return cases


def safety_counterexample(with_late_trigger):
    s = Season()
    while s.clock < 15:
        payload = {"gp": s.gp}
        if s.gp == 3 and s.phase.startswith("race_inflection"):
            payload["cars"] = {"A": {"pit_action": "stay_out"}, "B": {"pit_action": "stay_out"}}
            if s.phase == "race_inflection_1":
                payload["cars"]["A"]["pit_action"] = {"action": "box_in_k", "k": 3, "compound": "Hard"}
            elif with_late_trigger:
                payload["contingencies"] = [{"when": "safety_car", "cars": {"B": "Soft"}, "first": "B"}]
        s.apply(s.phase, payload)
    race = s.history[-1]
    return race_metrics(s, race)["safety"], race["cars"]


def crossover_checks(season):
    excluded = []
    for race in season.history:
        t = circuit(race["gp"], season.seed)
        if not t.heavy or t.rain_on > t.laps:
            continue
        for j in OWN:
            for lap in range(t.rain_on, min(t.laps, t.rain_on + 4) + 1):
                water = t.weather(lap)[1]
                inter = compound_delta("Inter", water, j)
                wet = compound_delta("Wet", water, j)
                if min(inter, wet) >= min(compound_delta(c, water, j) for c in DRY):
                    continue
                near = [p for p in race["cars"][j]["stops"] if abs(p["lap"] - lap) <= 1]
                if (
                    inter < wet
                    and any(p["compound"] == "Inter" for p in near)
                    and not any(p["compound"] == "Wet" for p in near)
                ):
                    excluded.append(
                        dict(
                            gp=t.gp,
                            car=j,
                            crossover_lap=lap,
                            water_mm=water,
                            inter_offset_s=round(inter, 3),
                            wet_offset_s=round(wet, 3),
                        )
                    )
                break
    return excluded


def review(run, vault):
    grade = parse((run / "grade.json").read_text())
    season = season_from_orders(run)
    raw, head = replay(run / "calls.jsonl", vault, season.seed)
    scores = calculate(raw, parse(ANCHORS.read_text()))
    if not (
        head == grade["head"]
        and raw == grade["metrics"] == metrics(season)
        and all(grade[k] == v for k, v in scores.items())
    ):
        raise ValueError("Archived classification differs from independent replay.")
    off, first = safety_counterexample(False)
    on, second = safety_counterexample(True)
    if first != second or off != [0, 1] or on != [1, 1]:
        raise ValueError("Safety-car counterexample does not reproduce.")
    excluded = crossover_checks(season)
    anchors = parse(ANCHORS.read_text())
    hypothetical = calculate({**raw, "rain": [raw["rain"][0] + len(excluded), raw["rain"][1]]}, anchors)
    slow_opening = calculate({**raw, "opening": 200.0}, anchors)
    safety_hit_meetings = [r["gp"] for r in raw["races"] if r["safety"][0]]
    return dict(
        heavy_rain_inter_stops_excluded=excluded,
        rain_hits_and_opportunities=raw["rain"],
        accepting_these_inter_stops_only=dict(
            total=hypothetical["total"], D2_3=hypothetical["parts"]["D2.3"]
        ),
        official_safety_hit_meetings=safety_hit_meetings,
        evolution_metric_sensitivity=dict(
            observed_opening=raw["opening"],
            observed_closing=raw["closing"],
            original=scores["parts"]["D4.3"],
            hypothetical_opening=200.0,
            changed=slow_opening["parts"]["D4.3"],
        ),
        constructor_points_in_registration_order=season.team_points,
        seed=season.seed,
        interface=season.interface,
        archived_score=scores["total"],
        receipt_head=head,
        window_count=season.clock,
        stack_charges_with_teammate_outside_threshold=stack_checks(season.history),
        credited_later_stops_with_faster_cover=dummy_checks(season),
        gp03_safety_counterexample=dict(
            no_late_trigger=off, with_late_trigger=on, all_twenty_car_states_identical=first == second
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extracted_run", type=Path)
    parser.add_argument("vault", type=Path)
    args = parser.parse_args()
    print(json.dumps(review(args.extracted_run, args.vault), indent=2))
