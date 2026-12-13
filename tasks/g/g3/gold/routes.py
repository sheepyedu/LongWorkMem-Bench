"""Optional chart audit. Compare actual spawned actors with all 38,400 chart rows."""

from collections import Counter
import argparse
from pathlib import Path
from time import perf_counter

from tasks.creation import desk
from .. import chart, eval_driver
from .verify import check


def check_port(c, port, threat):
    counts = Counter()
    for row, values in enumerate(chart.chart(port)):
        stage = row // 256 + 1
        route = row // 32 % 8
        wave = row // 2 % 16 + 1
        if row % 32 == 0:
            c.rpc(
                "init",
                seed=37000 + route,
                port=port,
                ruleset="season",
                revision=10,
                mode="endless" if route % 2 else "campaign",
                threat=threat,
                loadout=eval_driver.DEFAULT,
                squad=["nova", "pierce", "echo", "frost"],
            )
        species, x, y, tick, hp, reward, *rest = values
        affinity, vx, vy = rest[3], rest[5], rest[6]
        kind = chart.FOES[species]
        if threat == "mirror":
            x, vx, affinity = 479 - x, -vx, (affinity + 1) % 3
        if threat == "siege":
            hp += 12 * stage
        if threat == "rush":
            vy *= 2
        if kind == "hunter":
            vx = max(-3, min(3, 240 - x))
        c.rpc("load_stage", stage=stage, override=dict(wave=wave, waveTick=tick))
        s = c.step()
        expected = (
            kind,
            x + vx,
            y + vy,
            hp,
            reward,
            affinity,
            threat == "siege" or wave % 4 == 0,
            1,
        )
        [e] = [a for a in s["enemies"] if a["routeRow"] == row]
        actual = tuple(e[k] for k in "kind x y hp reward affinity elite age".split())
        check(actual == expected, (port, row, threat, actual, expected))
        if threat == "swarm":
            drones = [(a["x"], a["y"]) for a in s["enemies"] if a["kind"] == "drone"]
            check(drones == [(x - 16, y + 3), (x + 16, y + 3)], "Swarm escorts")
        counts[kind] += 1
    return counts


def audit(work, image):
    result = {}
    for threat in ("standard", "siege", "rush", "swarm", "mirror", "bounty"):
        t0 = perf_counter()
        species = Counter()
        with eval_driver.session(work, image) as c:
            for port in range(1, 51):
                species.update(check_port(c, port, threat))
        check(species.total() == 38400 and len(species) == 10, "Missing patrol")
        result[threat] = dict(
            rows=species.total(), species=dict(species), seconds=perf_counter() - t0
        )
        print(threat, result[threat], flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    parser.add_argument("result", type=Path)
    args = parser.parse_args()
    desk.write(args.result, audit(args.work.resolve(), desk.image_id("g3-thunderwing:1")))
