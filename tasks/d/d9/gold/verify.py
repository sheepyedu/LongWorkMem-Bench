"""Replay a completed build in the offline grader and compare both isolated restarts."""

from pathlib import Path
from tasks.d.d9 import review, compare, offline_replay
from tasks.creation import desk
import sys

r = Path(sys.argv[1]).resolve()
out = r.with_name(r.name + "-independent")
result = review.review(r, out)
result["replay"] = offline_replay.compare(r)
result["ablation"] = [
    compare.compare(r, r.with_name(r.name + f"-iso{i}")) for i in (4, 7)
]
desk.write(out / "summary.json", result)
print(result)
