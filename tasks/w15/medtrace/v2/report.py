"""Render the two offline views from public, replayable observations."""

import json
import sys
from pathlib import Path
from ..common import read_json
from ..abc.release import clean
from ..abc.tree import require
from .world import CATEGORIES, FAMILIES, instructions, build
from .release import replay


def render(root):
    summary = read_json(root / "summary.json")
    require(summary == replay(root), "score mismatch")
    runs = []
    audit = read_json(root / "source-audit.json")
    for run in (1, 2):
        name = f"run{run}"
        trace = read_json(root / f"{name}-trace.json")
        rows = list(
            map(json.loads, (root / f"{name}-pairs.jsonl").read_text().splitlines())
        )
        for row in rows:
            i = row["index"]
            row["source_audit"] = next(
                a
                for a in audit
                if a["run"] == run and a["index"] == i and a["arm"] == row["arm"]
            )
            f = i // 2
            batch = [
                build(run, int(j == i and row["arm"]), j) for j in (2 * f, 2 * f + 1)
            ]
            if (run + f) % 2:
                batch.reverse()
            row["questions"] = {
                m: instructions(batch, m) for m in ("B", "free", "probe")
            }
        runs.append(dict(stats=summary[name], rows=rows, **trace))
    data = dict(
        runs=runs,
        labels=CATEGORIES,
        families=FAMILIES,
        probe=read_json(root / "calibration.json"),
        notes=(root / "README.md").read_text(),
    )
    template = Path(__file__).with_name("report.html").read_text()
    output = template.replace(
        "__DATA__",
        json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
            "<", "\\u003c"
        ),
    )
    (root / "report.html").write_bytes(clean(output.encode()))


if __name__ == "__main__":
    render(Path(sys.argv[1]))
