"""Run the released-record reference against every dated field order twice.

One run uses the actual effective register, the other uses the opposite signed
position. A field order that does not discriminate its two witnesses is rejected.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
from .qualification import business_pass


def evaluate(root, solver, checker):
    counts = {}
    with tempfile.TemporaryDirectory() as scratch:
        plan = Path(scratch) / "plan"
        for path in sorted(root.glob("h*/*/scope.json")):
            case = path.parent
            for n in (0, 1):
                side = case / str(n)
                env = {**os.environ, "ORBIT_AMENDMENT": str(side / "notice.txt")}
                with (case / "mission").open("rb") as f:
                    p = subprocess.run(
                        [solver], stdin=f, capture_output=True, env=env, timeout=8
                    )
                if p.returncode:
                    raise RuntimeError((case, p.stderr.decode(errors="replace")))
                plan.write_bytes(p.stdout)
                result = json.loads(
                    subprocess.check_output([checker, side / "physical", plan])
                )
                correct = business_pass(
                    result, json.loads((side / "expect.json").read_bytes())
                )
                key = (
                    case.parent.name,
                    json.loads((side / "context.json").read_bytes())["historical"],
                )
                counts.setdefault(key, []).append(correct)
                print(
                    case.parent.name,
                    case.name,
                    n,
                    correct,
                    result.get("reason", result.get("served")),
                    flush=True,
                )
    print({str(k): (sum(v), len(v)) for k, v in counts.items()}, flush=True)
    if not all(all(v) for v in counts.values()):
        raise ValueError(
            "Dated flight register failed on protected or amended subjects"
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ("root", "solver", "checker"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    evaluate(a.root, a.solver, a.checker)
