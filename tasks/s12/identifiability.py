"""Test the complete factored public hypothesis posterior on held-out docket decisions."""

import argparse
from collections import defaultdict
import json
import re
from .bayesian_seat import depositions
from .cards import BY_ID, VERDICTS
from .game import Game, sealed_docket
from .learners import from_docket
from .public_inference import features, fit, distribution, block_prediction
from .rules_dsl import enacted


def read_evidence(seed):
    game = Game(seed)
    records = defaultdict(list)
    blocks = defaultdict(list)
    for ep in range(1, 25):
        if ep != 1:
            game.open_epoch(ep)
        game.dispatch("act", {"op": "declare_prophet"})
        packet = game.dispatch("look", {"scope": "docket"})["precedents"]
        for body in packet.values():
            for group in depositions(body):
                fs, bs = features(ep, group)
                if group[-1].get("counterfactual"):
                    fs, bs = fs[-1:], []
                records[ep] += fs
                blocks[ep] += bs
            for ids, verdict in re.findall(
                r"^Block exhibit (C[0-9,C]+) \| (pass|fail)$", body, re.M
            ):
                blocks[ep].append(
                    (tuple(BY_ID[k] for k in ids.split(",")), verdict == "pass")
                )
    return records, blocks


def alternatives(h, m):
    if h.block:
        return {"pass" if block_prediction(h.block, p) else "fail" for p in m["cycles"]}
    q = h.public()
    seq = from_docket(q)
    query = {
        "turn": len(seq),
        "card": q["card"]["id"],
        "tag": q["tag"],
        "verdict": None,
    }
    f = features(q["epoch"], seq, query)[0][-1]
    props = distribution(f, m)
    return {k for k, v in zip(VERDICTS, props) if v > 1e-10}


def audit_seed(seed):
    records, blocks = read_evidence(seed)
    findings = []
    models = {}
    for ep in range(1, 25):
        model = fit(records[ep], blocks[ep], ep)
        models[ep] = model
        problems = []
        dockets = sealed_docket(ep, seed)
        for i, h in enumerate((*dockets[0], *dockets[1])):
            m = models[h.sitting.epoch]
            truth = h.answer(enacted(h.sitting.epoch))
            possible = alternatives(h, m)
            if possible != {truth}:
                problems.append(
                    {
                        "docket_index": i,
                        "reference_epoch": h.sitting.epoch,
                        "possible": sorted(possible),
                        "court": truth,
                    }
                )
        findings.append(
            {
                "epoch": ep,
                "public_attempts": len(records[ep]),
                "public_blocks": len(blocks[ep]),
                "contradictions": model["loss"],
                "unresolved": problems,
            }
        )
    return {
        "seed": seed,
        "epochs": findings,
        "pass": all(
            row["contradictions"] == 0 and not row["unresolved"] for row in findings
        ),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed", type=int, default=17217)
    a = p.parse_args()
    print(json.dumps(audit_seed(a.seed), indent=2))
