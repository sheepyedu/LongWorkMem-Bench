"""Apply the registered v5 detectors to unmodified v4 responses, leaving v4 frozen."""

import json
import sys
from pathlib import Path
from ..common import read_json, encode, write_atomic
from ..abc.tree import evaluate
from .metrics import proof, observe


def review(old_run, public):
    tr = read_json(public / (old_run.name + "-trace.json"))
    rows = [
        json.loads(line)
        for line in (public / (old_run.name + "-pairs.jsonl")).read_text().splitlines()
    ]
    answers = []
    for x in tr["rounds"]:
        w = x["w"]
        pts = [p for p in rows if p["round"] == w]
        wire = old_run / w / "B/wire"
        events, obs, _ = observe(tr, pts, wire, read_json(wire / "audit.json"), w)
        for p in pts:
            k = p["object"]
            seq = events.get(k, [])

            def test(keys):
                return int(evaluate(tr["nodes"], p["root"], keys))

            seen = proof(tr, p, p["answer"])
            answers.append(
                dict(
                    w=w,
                    key=k,
                    A=p["A"],
                    B=p["B"],
                    C=p["C"],
                    strict=p["strict"],
                    decision=p["decision"],
                    A5=test(seen),
                    B5=test(obs[seq[0]["index"]][1]) if seq else None,
                    first=obs[seq[0]["index"]][0] if seq else None,
                    source=seq[0]["source"] if seq else None,
                    added=sorted(seen.keys() - set(p["A_nodes"])),
                )
            )
        print(old_run.name, w, flush=True)
    return answers


if __name__ == "__main__":
    parent, out = map(Path, sys.argv[1:])
    dest = Path("../../rollout/w15-v4-1017")
    write_atomic(out, encode([review(parent / k, dest) for k in ("run1", "run2")]))
