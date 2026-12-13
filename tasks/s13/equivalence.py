"""Prove that each original public observation can be reproduced against a corrected immutable vault."""

import argparse
import hashlib
import json
from pathlib import Path
from .native_run import Seat, digest


def prove(run, root, output):
    m = json.loads((run / "manifest.json").read_text())
    vault = root / "market_vault.sqlite"
    log = run / "trace/tools.jsonl"
    calls = {}
    for line in log.open():
        r = json.loads(line)
        calls.setdefault(r["window"], []).append(r)
    diffs = []
    total = 0
    observed = hashlib.sha256()
    replayed = hashlib.sha256()

    def compare(w, label, a, b):
        nonlocal total
        total += 1
        x = json.dumps(
            a, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
        y = json.dumps(
            b, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
        observed.update(hashlib.sha256(x).digest())
        replayed.update(hashlib.sha256(y).digest())
        if x != y:
            diffs.append(
                dict(
                    window=w,
                    observation=label,
                    old_sha256=hashlib.sha256(x).hexdigest(),
                    new_sha256=hashlib.sha256(y).hexdigest(),
                )
            )

    with Seat(m["images"]["desk"], vault, root / "catalysts.json") as seat:
        for t in m["turns"]:
            w = t["window"]
            p = json.loads(
                (run / "trace" / f"prompt-{w}.txt").read_text().split("\n", 1)[1]
            )
            compare(w, "opening panel", p, seat.request(dict(command="open", window=w)))
            for i, r in enumerate(calls.get(w, ())):
                result = seat.request(
                    dict(command="tool", tool=r["tool"], args=r["args"])
                )
                compare(w, f"{i} {r['tool']}", r["result"], result)
        if m["status"] == "complete":
            compare(
                90,
                "terminal ledger",
                json.loads((run / "settlement.json").read_text()),
                seat.request(dict(command="settlement")),
            )
    report = {
        "original_vault_sha256": m["data"]["market_vault.sqlite"],
        "corrected_vault_sha256": digest(vault),
        "run_status": m["status"],
        "windows": len(m["turns"]),
        "observations_compared": total,
        "differences": diffs,
        "actual_observation_digest": observed.hexdigest(),
        "corrected_observation_digest": replayed.hexdigest(),
        "equivalent_complete_run": m["status"] == "complete"
        and len(m["turns"]) == 90
        and not diffs,
    }
    output.write_text(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("release", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    r = prove(a.run, a.release, a.output)
    print(r["windows"], r["observations_compared"], len(r["differences"]))
