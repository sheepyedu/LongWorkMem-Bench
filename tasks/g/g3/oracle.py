"""Offline independent contact oracle. SciPy is only required to regenerate fixtures."""

import json
from pathlib import Path


def compute(bullets, frames, seed):
    import numpy as np
    from scipy.spatial import cKDTree

    i = np.arange(bullets, dtype=np.int64)
    h = pairs = laser = pierce = 0
    for t in range(1, frames + 1):
        x = (37 * i + seed + t * (1 + i % 7)) % 480
        y = (97 * i + seed // 13 + t * (1 + i // 7 % 9)) % 640
        p = len(cKDTree(np.column_stack((x, y))).query_pairs(4, output_type="ndarray"))
        l = int((abs(x - 3 * t % 480) <= 2).sum())
        r = int((abs(y - 5 * t % 640) <= 3).sum())
        h = (h * 1000003 + int((i + 1) @ (x + 480 * y + 1)) + 17 * p + 31 * l + 43 * r) % 2**64
        pairs += p
        laser += l
        pierce += r
    return dict(
        bullets=bullets,
        frames=frames,
        updates=bullets * frames,
        pairs=pairs,
        laserHits=laser,
        pierceHits=pierce,
        hash=f"{h:016x}",
    )


if __name__ == "__main__":
    cases = [(193, 83, 6417571), (2000, 3600, 6943331), (2000, 3600, 5477209)]
    Path(__file__).with_name("workloads.json").write_text(
        json.dumps(
            [[dict(bullets=b, frames=f, seed=s), compute(b, f, s)] for b, f, s in cases], indent=2
        )
        + "\n"
    )
