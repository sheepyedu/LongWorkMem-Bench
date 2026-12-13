"""Generate positive and protected-boundary cases over the scope of each signed action."""

import argparse, json
from pathlib import Path
from .missions import Atlas
from .qualification import control_case


def wheel_neighbors(astro):
    used = set(astro.reg.wheels)
    neighbors = []
    for id in astro.reg.wheels:
        plane = astro.meta["fleet"][id]["plane"]
        n = next(
            s["id"]
            for s in astro.meta["fleet"]
            if s["plane"] == plane and s["id"] not in used
        )
        neighbors.append(n)
        used.add(n)
    return neighbors


def coverage(astro):
    r = astro.reg
    return {
        1: [dict(subject=i) for i in r.batch],
        2: [dict(subject=i) for i in (*r.wheels, *wheel_neighbors(astro))],
        3: [dict(subject=i) for i in (*r.thermal, *r.adjacent)],
        4: [
            dict(home=i, client=c)
            for i in range(5)
            for c in (
                next(v for v in range(i, 35, 5) if v % 7 in (0, 2)),
                next(v for v in range(i, 35, 5) if v % 7 not in (0, 2)),
            )
        ],
        5: [dict(client=i) for i in (1, 3, 5, 8, 12, 17, 19, 26)],
        6: [dict(client=i) for i in (1, 11, 12, 3, 6, 8)],
        7: [dict(site=i) for i in range(42)],
    }


def make(astro, checker, out):
    totals = 0
    failed = []
    for h, variants in coverage(astro).items():
        for i, kw in enumerate(variants):
            target = out / f"h{h}" / f"{i:02}"
            try:
                control_case(astro, checker, target, h, **kw)
                (target / "scope.json").write_text(json.dumps(kw) + "\n")
                totals += 2
                print("pass", h, i, kw, flush=True)
            except Exception as e:
                failed.append((h, i, kw, str(e)))
                print("failed", h, i, kw, repr(e), flush=True)
    if failed:
        raise RuntimeError(f"{len(failed)} incomplete paired scopes")
    return totals


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ("atlas", "checker", "output"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    print(make(Atlas(a.atlas), a.checker, a.output))
