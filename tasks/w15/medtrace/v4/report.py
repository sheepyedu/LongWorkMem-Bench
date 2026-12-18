"""Self-contained Chinese audit explorer. No network calls from the page."""

import json
from pathlib import Path
import sys
from ..common import encode, read_json
from ..abc.release import clean
from .replay import run
from .desk import require


def render(out, partial=False):
    data = []
    for name in ["run1", "run2"]:
        if partial and not (out / (name + "-trace.json")).exists():
            continue
        rec = read_json(out / (name + "-trace.json"))
        rec["rows"] = list(
            map(json.loads, (out / (name + "-pairs.jsonl")).read_text().splitlines())
        )
        rec["cf"] = {} if partial else read_json(out / (name + "-interventions.json"))
        rec["review"] = read_json(out / (name + "-review.json"))
        if not partial:
            rec["failed"] = read_json(out / (name + "-failed-tools.json"))
            rec["reserves"] = read_json(out / "reserves.json")[name]
            rec["closing"] = read_json(out / "closing.json")[name]
        rec["summary"] = run(out, name, partial)
        data.append(rec)
    if not partial:
        require(
            {d["run"]: d["summary"] for d in data} == read_json(out / "summary.json"),
            "score drift",
        )
    paired = out / "comparison.json"
    payload = dict(
        runs=data,
        old=[] if paired.exists() else read_json(out / "baseline.json"),
        notes=(out / "README.md").read_text() if not partial else "测试中",
    )
    if paired.exists():
        payload["comparison"] = read_json(paired)
        if (out / "draft10.json").exists():
            payload["earlier"] = read_json(out / "draft10.json")
    template = Path(__file__).with_name("report.html").read_text()
    (out / "report.html").write_bytes(
        clean(
            template.encode().replace(
                b"__DATA__", encode(payload).replace(b"<", b"\\u003c")
            )
        )
    )


if __name__ == "__main__":
    render(Path(sys.argv[1]), "--partial" in sys.argv)
