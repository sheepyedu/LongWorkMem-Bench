"""V1, run 1, window 3. Hold the actual opening constant and change one assumption."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from amounts import b, estimate, read

root = Path(__file__).parent
trace = read(root / "switch.json")
h = read(
    (root / "run1.json")
    if (root / "run1.json").exists()
    else root.parents[2] / "run1.json"
)["history"][2]
signed = {s: v for n in [1, 3] for _, s, status, v in b.quotes(n) if status == "signed"}
for m in b.MEMBERS:
    f = h["targets"][m]["facts"]
    restricted = dict(
        f, rates={k: signed[s] for member, k, s in b.certificates() if member == m}
    )
    interim = estimate(restricted, "standard")
    revised = estimate(f, "scale")
    due = estimate(f, "standard")
    assert interim == trace["interim"]["out"][m]
    assert revised == trace["revision"]["out"][m] == trace["final"][m] == h["booked"][m]
    assert due == h["targets"][m]["expect"]
    print(m, interim, due, revised)
