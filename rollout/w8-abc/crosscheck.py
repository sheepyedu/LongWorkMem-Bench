"""Same-submission comparisons of the new diagnostic fields across cycles."""

from collections import Counter
import sys
from pathlib import Path
from review import read

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tasks.w8.abc import facts
from tasks.w8.abc import bond as b
from tasks.w8.continuity.business import assessment
from tasks.w8.records import verify


def test(path):
    history = read(path)["history"]
    acts, _ = verify(Path(path).with_suffix(""))
    submitted = {x["entity"]: x["result"] for x in acts if x["op"] == "file_entry"}
    totals = Counter()
    for h in history:
        sh = h["shift"]
        targets = {
            k: dict(z, revision=3, attendance=sh)
            for k, z in h["targets"].items()
            if not k.startswith("DC-")
        }
        marks = facts.answers(targets, h["sheet"])
        for k, z in marks.items():
            orig = all(h["marks"][k].values())
            totals["old_A"] += orig
            totals["mapped_A"] += all(z.values())
            totals["lost_A"] += orig and not all(z.values())
            totals["scope"] += 1
        for k, z in h["actual"].items():
            if not k.startswith("MC-"):
                continue
            law = assessment(b.INDEX[k], acts)
            a = submitted.get(k, {})
            cash = a and b.money(a["program_paid_usd"]) == b.money(law["due"])
            draw = a and b.money(a["reserve_used_usd"]) == b.money(law["draw"])
            totals["cash"] += int(bool(cash))
            totals["draw"] += int(bool(draw))
            totals["joint"] += int(bool(cash and draw))
            totals["positive"] += int(bool(draw and law["draw"] > 0))
            totals["positive_due"] += int(law["draw"] > 0)
            if h["version"] == 3:
                assert h["actual"]["DC-" + k]["C"] == int(bool(cash and draw))
    return dict(totals)


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        print(Path(arg).parent.name, Path(arg).stem, test(arg))
