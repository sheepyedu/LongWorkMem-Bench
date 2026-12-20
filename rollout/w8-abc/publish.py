"""Build a local, self-contained HTML report after both official replays."""

import json
from pathlib import Path
import sys
from review import read, verify


def publish(root):
    template = Path(__file__).with_name("template.html").read_text()
    runs = [read(root / f"run{i}.json") for i in (1, 2)]
    for run in runs:
        verify(run)
        assert len(run["history"]) == 14
    data = dict(runs=runs, **read(root / "findings.json"))
    if (root / "trials.json").exists():
        from papercheck import audit

        data["paper"] = read(root / "trials.json")
        data["checks"] = audit(data["paper"])
        data["examples"] = read(root / "excerpts3.json")
    payload = json.dumps(
        data, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).replace("<", "\\u003c")
    (root / "report.html").write_text(template.replace("__DATA__", payload))


if __name__ == "__main__":
    publish(Path(sys.argv[1]))
