"""Compile a standalone evidence explorer using only released JSON artifacts."""

from pathlib import Path
import sys
import json
from .release import clean
from ..common import read_json


def render(root):
    runs = []
    for name in ("run1", "run2"):
        rows = [
            json.loads(line)
            for line in (root / (name + "-paired.jsonl")).read_text().splitlines()
        ]
        runs.append(
            dict(
                name=name,
                rows=rows,
                windows=read_json(root / (name + "-trajectory.json")),
                summary=read_json(root / (name + "-summary.json")),
            )
        )
    template = Path(__file__).with_name("explorer.html").read_text()
    data = dict(
        runs=runs,
        notes=(root / "findings.md").read_text(),
        probe=read_json(root / "preflight.json"),
    )
    text = template.replace(
        "__PAYLOAD__",
        json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
            "<", "\\u003c"
        ),
    )
    (root / "report.html").write_bytes(clean(text.encode()))


if __name__ == "__main__":
    render(Path(sys.argv[1]))
