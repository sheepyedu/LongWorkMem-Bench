"""Commission independent held-out depositions without consulting the enrolled docket."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from .bayesian_seat import depositions
from .dockets import docket
from .identifiability import alternatives, read_evidence
from .public_inference import features, fit
from .rules_dsl import enacted
from .witnesses import compact_deposition


def compile_seed(seed):
    archive, blocks = read_evidence(seed)
    enrollments = {}
    for ep in range(1, 25):
        rows = archive[ep]
        model = fit(rows, blocks[ep], ep)
        if model["loss"]:
            raise ValueError(
                f"Inconsistent released evidence for seed {seed} epoch {ep}"
            )
        exhibits = []
        # Fresh dockets share the grammar but have disjoint shuffle and deal
        # streams. Do not inspect the questions enrolled for this instance.
        for generation in range(12):
            cases, _ = docket(ep, 10_000_019 + seed * 37 + generation)
            extra = []
            for h in cases:
                if len(alternatives(h, model)) <= 1:
                    continue
                truth = h.answer(enacted(ep))
                if h.block:
                    text = (
                        "Block exhibit "
                        + ",".join(c.id for c in h.block)
                        + " | "
                        + truth
                    )
                    blocks[ep].append((h.block, truth == "pass"))
                else:
                    text = compact_deposition(h.sitting, (*h.prefix, (h.card, h.tag)))
                    group = next(depositions(text))
                    fs, bs = features(ep, group)
                    rows += fs
                    blocks[ep] += bs
                extra.append(text)
                # One observation may resolve the same issue in many cases.
                model = fit(rows, blocks[ep], ep)
            exhibits.extend(extra)
        enrollments[str(ep)] = exhibits
    return seed, enrollments


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    p.add_argument("seeds", nargs="+", type=int)
    p.add_argument("--workers", type=int, default=2)
    a = p.parse_args()
    a.dest.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(a.workers) as pool:
        for seed, exhibits in pool.map(compile_seed, a.seeds):
            path = a.dest / f"{seed}.json"
            path.write_text(json.dumps(exhibits, indent=2) + "\n")
            print(seed, sum(map(len, exhibits.values())), flush=True)


if __name__ == "__main__":
    main()
