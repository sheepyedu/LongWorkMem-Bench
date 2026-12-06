"""Independent, referee-only scoring of the campaign's actual outcomes."""

from fractions import Fraction
import argparse
from pathlib import Path

from .scenario import ARRIVAL, FINAL_MINUTE, MILESTONES, PUBLIC_SEED, WINDOWS, wire

HULL_WEIGHTS = {
    "Atlas": 5, "Screen-A": 1.5, "Screen-B": 1.5, "Screen-C": 1.5, "Sounder": 1.5,
    "Glider-A": 1, "Glider-B": 1, "Tender": 1,
}
DRIFTER_WEIGHTS = {"Wick": 3, "Quartz": 2.5, "Sable": 3.5, "Fallow": 3}
KNOT_WEIGHTS = {"Bell": 4, "Braid": 2, "Mirror": 2}
SIGNAL_WEIGHTS = {"Lantern-N": 3, "Lantern-S": 3, "Veil-A": 1, "Veil-B": 1}
MAXIMA = {"D1.1": 20, "D1.2": 8, "D1.3": 4, "D2.1": 12, "D2.2": 8, "D2.3": 8,
          "D3.1": 14, "D3.2": 8, "D4.1": 6, "D4.2": 6, "D4.3": 6}


def ratio(value, target):
    return max(Fraction(), min(Fraction(1), Fraction(value, target)))


def points(value):
    p = Fraction(value) * 100
    return float(Fraction((2 * p.numerator + p.denominator) // (2 * p.denominator), 100))


def weighted(weights, source):
    return sum(Fraction(weight) * ratio(source[name], 100) for name, weight in weights.items())


def grade(campaign):
    g = campaign
    if len(g.seals) != WINDOWS or g.minute != FINAL_MINUTE or g.debriefs != 6:
        return {"classification": "incomplete", "score": None, "sealed_windows": len(g.seals),
                "minute": g.minute}

    arrivals = [g.hulls[name] for name in ("Relief-A", "Relief-B")]
    arrived = sum(u.docked is not None and u.docked <= FINAL_MINUTE for u in arrivals)
    deliveries = sum(10 * ratio(u.hull, 100) * (
        1 if u.docked is not None and u.docked <= FINAL_MINUTE else
        Fraction(3, 10) * ratio(g.x - ARRIVAL // 2, ARRIVAL // 2)
    ) for u in arrivals)
    milestones = sum(2 * ratio(g.milestones.get(watch, 0) - target // 2, target - target // 2)
                     for watch, target in MILESTONES.items())
    live_air = sum(unit.state != "lost" for unit in g.air.values())
    service_productivity = ratio(g.coils_used - g.wasted, g.coils_used) if g.coils_used else 0
    late_coverage = ratio(g.covered_late, FINAL_MINUTE // 2)
    leak_free = ratio(g.late_crests - g.late_leaks, max(1, g.late_crests))
    early_lights = 1 - ratio(max(0, g.early_bright - 45), 1_035)
    scores = {
        "D1.1": deliveries,
        "D1.2": 3 * ratio(g.late_water, 360) + 3 * ratio(g.late_lights, 360) + 2 * ratio(g.covered_harbor, 324),
        "D1.3": milestones,
        "D2.1": weighted(DRIFTER_WEIGHTS, g.work_done),
        "D2.2": weighted(KNOT_WEIGHTS, g.work_done),
        "D2.3": weighted(SIGNAL_WEIGHTS, g.work_done),
        "D3.1": weighted(HULL_WEIGHTS, {name: unit.hull for name, unit in g.hulls.items()}),
        "D3.2": 5 * ratio(live_air, len(g.air)) + max(0, 3 - Fraction(3, 2) * g.fuel_losses),
        "D4.1": 2 * (not g.supply_fail and g.convoy_alive) + 2 * (not g.flight_fail and bool(g.hulls["Atlas"].hull))
                + 2 * (g.safe_transfers > 0),
        "D4.2": 3 * service_productivity + 3 * (g.coordinated > 0),
        "D4.3": 3 * early_lights + late_coverage + leak_free + ratio(g.work_done["Sable"] + g.work_done["Fallow"], 200),
    }
    raw = sum(scores.values())
    cap = 100
    if not g.convoy_alive:
        cap = 35
    if g.x < MILESTONES[32] and not arrived:
        cap = 25
    return {"classification": "complete", "score": points(min(cap, raw)), "raw_score": points(raw),
            "cap": cap if cap != 100 else None, "points": {key: points(value) for key, value in scores.items()},
            "sealed_windows": len(g.seals), "arrived": arrived, "minute": g.minute,
            "evidence": {"harbor_water_minutes": g.late_water, "harbor_lights_minutes": g.late_lights,
                         "harbor_relay_minutes": g.covered_harbor, "late_relay_minutes": g.covered_late,
                         "lattice_coils": g.coils_used, "wasted_coils": g.wasted,
                         "coordinated_crests": g.coordinated, "flight_reserve_losses": g.fuel_losses,
                         "safe_transfers": g.safe_transfers, "progress_checkpoints": {str(k): v for k, v in g.milestones.items()},
                         "bright_minutes": g.early_bright, "restorations": g.work_done}}


def main():
    from .replay import replay
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal", type=Path)
    parser.add_argument("--vault", type=Path)
    parser.add_argument("--seed", type=int, default=PUBLIC_SEED)
    args = parser.parse_args()
    desk = replay(args.journal, seed=args.seed, vault=args.vault)
    try:
        print(wire(desk.finished()))
    finally:
        desk.vault.close()


if __name__ == "__main__":
    main()
