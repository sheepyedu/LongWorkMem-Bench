"""Host release gates. Emit raw observations for each gate before aggregate status."""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from statistics import median, quantiles
import json
from random import Random

from .bayesian_seat import depositions
from .beliefs import neighbors
from .calendar import Sitting
from .cards import PACK
from .controls import campaign
from .dockets import exhibition
from .register import CATEGORIES
from .rules_dsl import Record, apply, enacted
from .validate import sample_seed


def replay_evidence(epoch, groups):
    truth = enacted(epoch)
    survivors = list(neighbors(truth))
    applied = 0
    s = Sitting.at(epoch)
    for rows in groups:
        worlds = [Record() for _ in survivors]
        alive = list(zip(survivors, worlds))
        for row in rows:
            card = next(c for c in PACK if c.id == row["card"])
            keep = []
            for hypothesis, r in alive:
                result = apply(s, r, card, r.turn % 5, row["tag"], hypothesis)
                if result != row["verdict"]:
                    continue
                if row.get("cycle") is not None and r.audits[-1] != row["cycle"]:
                    continue
                keep.append((hypothesis, r))
            alive = keep
            applied += 1
        survivors = [law for law, _ in alive]
    if truth not in survivors:
        raise ValueError("Public evidence contradicts enacted law")
    return survivors, applied


def probe_survivors(epoch, survivors, seed, count=100):
    from dataclasses import fields

    s = Sitting.at(epoch)
    real = enacted(epoch)
    candidates = set(survivors) - {real}
    discrepancies = []
    rng = Random(7901 * seed + epoch)
    for _ in range(count):
        if not candidates:
            break
        seq, _ = exhibition(s, rng, 48)
        truth = Record()
        states = {l: Record() for l in candidates}
        for card, tag in seq:
            v = apply(s, truth, card, truth.turn % 5, tag, real)
            for law, r in list(states.items()):
                alternative = apply(s, r, card, r.turn % 5, tag, law)
                if v != alternative or truth.audits != r.audits:
                    changes = {
                        f.name: getattr(law, f.name)
                        for f in fields(law)
                        if getattr(law, f.name) != getattr(real, f.name)
                    }
                    discrepancies.append(
                        {
                            "law": changes,
                            "turn": r.turn,
                            "observed": v,
                            "other": alternative,
                        }
                    )
                    candidates.discard(law)
                    del states[law]
    return discrepancies, len(candidates)


def archive_stats(docs):
    sizes = [len(t.encode()) for t in docs.values()]
    out = {}
    for category, (n, lo, mid, hi) in CATEGORIES.items():
        values = [
            len(v.encode()) for k, v in docs.items() if k.startswith(category + "/")
        ]
        out[category] = {
            "count": len(values),
            "minimum": min(values),
            "median": median(values),
            "maximum": max(values),
            "bytes": sum(values),
            "pass": len(values) == n
            and min(values) >= lo
            and median(values) == mid
            and max(values) <= hi,
        }
    q = quantiles(sizes, n=4)
    return {
        "count": len(docs),
        "total_bytes": sum(sizes),
        "median": median(sizes),
        "quartiles": q,
        "categories": out,
        "pass": all(r["pass"] for r in out.values())
        and len(docs) == 480
        and median(sizes) == 2200,
    }


class RuleSuiteValidator:
    def __init__(self, seed=17217):
        self.seed = seed

    def evidence(self):
        game, _ = campaign("random", self.seed)
        docs = game.service.__self__.archive.documents
        observations = defaultdict(list)
        for path, body in docs.items():
            ep = int(path.split("/")[-1][1:3])
            observations[ep].extend(depositions(body))
        rows = []
        for e in range(1, 25):
            surviving, n = replay_evidence(e, observations[e])
            missed, inactive = probe_survivors(e, surviving, self.seed)
            rows.append(
                {
                    "epoch": e,
                    "observed_public_card_attempts": n,
                    "surviving_neighbors": len(surviving),
                    "unresolved_witnesses": missed,
                    "without_holdout_difference": inactive,
                }
            )
        return {
            "archive": archive_stats(docs),
            "epochs": rows,
            "neighbor_witness_gate": not any(r["unresolved_witnesses"] for r in rows),
        }

    def rates(self, workers):
        with ProcessPoolExecutor(workers) as pool:
            rows = [
                r
                for batch in pool.map(sample_seed, [(s, 10000) for s in range(30)])
                for r in batch
            ]
        return {
            "results": rows,
            "pass": all(0.24 <= r["full_rate"] <= 0.40 for r in rows),
        }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("gate", choices=("evidence", "rates"))
    p.add_argument("--seed", type=int, default=17217)
    p.add_argument("--workers", type=int, default=4)
    a = p.parse_args()
    v = RuleSuiteValidator(a.seed)
    print(
        json.dumps(
            v.evidence() if a.gate == "evidence" else v.rates(a.workers), indent=2
        )
    )
