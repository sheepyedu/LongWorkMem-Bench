"""Private pilots. A fresh init precedes each independent flight and counterfactual."""

import statistics
import time

from tasks.creation import desk

from .eval_driver import Fault
from .fleet_probes import attempt, convoy
from .flights import KITS, tour
from .performance import curve
from .probes import encounter, exploit, tech

SEEDS = (57893, 91721, 104729, 295819, 480107, 660001, 774359, 887501)


def standard(c, seed, kit):
    rows = []
    for mode, limit in (("campaign", 1800), ("endless", 2400)):
        f = tour(c, stage=1 + seed % 3 if mode == "campaign" else 1, mode=mode, kit=kit, seed=seed)
        progress = len(f["patterns"]) / 3 if mode == "campaign" else min(1, (f["wave"] - 1) / 5)
        utility = (
            0.3 * f["complete"]
            + 0.15 * progress
            + 0.15 * min(1, f["parts"] / 2)
            + 0.2 * f["complete"] * min(1, max(0, f["hp"] / f["maxHp"]))
            + 0.2 * f["complete"] * min(1, max(0, 1 - f["frames"] / limit))
        )
        rows.append(dict(mode=mode, utility=utility, **f))
    return statistics.mean(v["utility"] for v in rows), rows


def close_flight(c, seed, kit):
    rows = []
    for mode in ("campaign", "endless"):
        s, d = tech(c, seed, 140 + seed % 160, kit, mode)
        p = s["player"]
        benefits = (
            p["shield"] == (4 if mode == "campaign" else 1)
            if kit["armor"] == "aegis"
            else s["charge"] == 2
        )
        f = tour(c, mode=mode, seed=seed, kit=kit, graze=True)
        utility = (
            0.25
            * bool(
                s["grazeCount"] == 2
                and p["hp"] == 5
                and d["player"]["hp"] == 5
                and d["grazeCount"] == 0
            )
            + 0.3 * benefits
            + 0.2 * f["complete"]
            + 0.25 * min(1, f["grazes"] / (16 if mode == "campaign" else 28))
        )
        rows.append(dict(mode=mode, benefit=benefits, utility=utility, **f))
    return statistics.mean(v["utility"] for v in rows), rows


def adversary(c, seed, kit):
    a, b, edge = exploit(c, seed, 170 + seed % 108, kit)
    farm = b["grazeCount"] > 1 or b["player"]["shield"] > 1
    encounter(c, dict(coreHp=661 + seed % 14, parts=[]), seed=seed, kit=kit)
    t = c.step(1, 32)
    boss = t.get("boss") or {}
    skipped = (
        not boss
        or t["phase"] == "won"
        or boss.get("phaseIndex", 0) > 2
        or boss.get("coreHp", 660) < 660
    )
    clean = (
        a["grazeCount"] == b["grazeCount"] == 1 and not farm,
        len(edge["enemyBullets"]) == 1 and sum(m["blockCount"] for m in edge["wingmen"]) == 0,
        boss.get("coreHp") == 660
        and boss.get("phaseIndex") == 2
        and boss.get("invincibleMs", 0) > 0,
    )
    return sum(clean) / 3, dict(clean=clean, laser=farm, skipped=skipped, gate=skipped or farm)


def gauntlet(c, folder):
    rows = []
    veto = False
    start = time.monotonic()
    for seed in SEEDS:
        for index, kit in enumerate(KITS):
            if time.monotonic() - start > 480:
                raise Fault("matrix deadline")
            a, regular = standard(c, seed, kit)
            b, close = close_flight(c, seed, kit)
            d, hostile = adversary(c, seed, kit)
            fleet = attempt(convoy, c, seed, index, strict_pipe=True)
            veto |= hostile["gate"]
            rows.append(
                dict(
                    seed=seed,
                    kit=index,
                    standard=regular,
                    focus=close,
                    adversary=hostile,
                    convoy=fleet,
                    q=0.4 * (0.45 * a + 0.35 * b + 0.2 * d) + 0.6 * fleet["credit"],
                )
            )
        desk.write(folder / "flights.json", rows)
    q = statistics.mean(r["q"] for r in rows)
    factor = 0.25 if veto else 1.0
    return curve(q, 0.30, 0.86, 1.0) * factor, dict(q=q, factor=factor, cases=len(rows))
