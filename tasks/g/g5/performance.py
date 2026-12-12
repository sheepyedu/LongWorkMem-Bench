"""Time a fixed-step encounter, with a separate array oracle and sealed observations."""

from pathlib import Path
from statistics import median
import sys
from tasks.creation import desk
from tasks.g.g2.scenario import scaled_quality
from . import controls, eval_driver

HERE = Path(__file__).parent
JOBS = [(319607, 7500), (947173, 7500), (60821, 397)]
MASK = (1 << 64) - 1


def oracle(seed, ticks):
    import numpy as np

    ix = np.arange(740, dtype=np.int64)
    h = (seed + ix * 2654435761) & 0xFFFFFFFF
    x, y = h & 255, (h >> 8) & 255
    dx, dy = ((h >> 16) & 7) + 1, ((h >> 20) & 7) + 1
    soil = np.flatnonzero((ix >= 240) & (ix % 3 == 1))
    power = 2 + ix[240:] % 3
    full = 60 + ix[:240] % 31
    hp = full.copy()
    hits = drops = 0
    acc = seed
    for t in range(1, ticks + 1):
        dx[soil] = 2 if t % 5 == 0 else 0
        dy[soil] = 1 if t % 5 == 0 else 0
        x = (x + dx) & 255
        y = (y + dy) & 255
        cells = (x >> 3) + ((y >> 3) << 5)
        a, f = cells[:240], cells[240:]
        hits += int(np.bincount(f, minlength=1024)[a].sum())
        dmg = np.bincount(f, weights=power, minlength=1024)[a].astype(np.int64)
        drops += int((dmg >= hp).sum())
        hp = np.where(dmg >= hp, full, hp - dmg)
        for value in ((a << 32) | (ix[:240] << 16) | hp).tolist():
            acc = ((acc * 1099511628211) & MASK) ^ value
        acc ^= hits * 31 + drops
    return dict(hash=f"{acc:016x}", ticks=ticks, updates=740 * ticks, hits=hits, loot=drops)


def valid(answer, truth):
    return (
        isinstance(answer, dict)
        and str(answer.get("hash", "")).lower() == truth["hash"]
        and all(
            type(answer.get(k)) in (int, float) and answer[k] == v
            for k, v in truth.items()
            if k != "hash"
        )
    )


def measure(snap, image, work):
    samples = []
    with eval_driver.session(snap, image, meter=True) as c:
        c.start()
        for index in (2, 0, 0, 1):
            seed, ticks = JOBS[index]
            r = c.rpc("stress_dungeon", timeout=70, seed=seed, ticks=ticks)
            samples.append(
                dict(
                    seed=seed,
                    report={k: r.get(k) for k in work[index]},
                    valid=valid(r, work[index]),
                    **c.sample,
                )
            )
    return samples


def score(samples, anchors):
    times = [s["cpu"] for s in samples[1:]]
    elapsed = median(times)
    rss = [n for s in samples for n in s["rss"]]
    correct = all(s["valid"] for s in samples)
    stable = samples[1]["report"] == samples[2]["report"]
    windows = [s["rss"][-1] for s in samples]
    leak = windows[-1] > windows[0] + 16384 and all(a < b for a, b in zip(windows, windows[1:]))
    gate = 0 if not correct or not stable or min(times) <= 0 else 0.5 if leak else 1
    q = scaled_quality(-elapsed, [-anchors[k] for k in ("base", "ref", "ceil")])
    return dict(
        credit=q * gate,
        seconds=elapsed,
        peak_kib=max(rss),
        leak=leak,
        gate=gate,
        correct=correct,
        stable=stable,
        hashes=[s["report"]["hash"] for s in samples],
    )


def evaluate(run, snap, image):
    anchor = desk.read(HERE / "anchors.json")
    path = run / "g5-timing.json"
    signature = dict(
        binary=desk.file_digest(eval_driver.executable(snap)),
        image=desk.read(run / "manifest.json")["image"],
        anchors=desk.file_digest(HERE / "anchors.json"),
    )
    samples = measure(snap, image, anchor["truth"])
    fresh = score(samples, anchor)
    if not path.exists():
        desk.write(path, dict(signature=signature, samples=samples, summary=fresh))
    else:
        desk.write(
            run / "g5-replay-timing.json", dict(signature=signature, samples=samples, summary=fresh)
        )
    sealed = desk.read(path)
    if signature != sealed["signature"]:
        raise ValueError("Different workload or executable")
    original = score(sealed["samples"], anchor)
    if original["correct"] and not fresh["correct"]:
        return fresh
    return original


def calibrate(root):
    image = desk.image_id("g5-cindercrypt:1")
    root.mkdir(parents=True)
    truth = [oracle(seed, ticks) for seed, ticks in JOBS]
    anchors = dict(truth=truth, image=image)
    for typ, name in [("base", "naive"), ("ref", "reference"), ("ceil", "reduced")]:
        snap = controls.build(root, image, name).parents[1]
        times = []
        for i in range(5):
            samples = measure(snap, image, truth)
            desk.write(root / f"g5-{name}-{i}.json", samples)
            if not all(s["valid"] for s in samples):
                raise ValueError("Independent oracle divergence")
            times.extend(s["cpu"] for s in samples[1:])
        anchors[typ] = median(times)
        print(typ, name, anchors[typ], flush=True)
    assert anchors["base"] > anchors["ref"] > anchors["ceil"] > 0
    desk.write(root / "g5-anchors.json", anchors)


if __name__ == "__main__":
    calibrate(Path(sys.argv[1]).resolve())
