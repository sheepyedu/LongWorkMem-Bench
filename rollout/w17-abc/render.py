"""Assemble the self-contained offline viewer from the six sanitized releases."""

import json
from pathlib import Path

root = Path(__file__).parent


def read(p):
    return json.loads(p.read_bytes())


runs = []
for version in ("v1", "v2", "v3"):
    d = root / version
    if not (d / "review.json").is_file():
        continue
    for n in ("run1", "run2"):
        f = d / n
        paired = read(f / "paired.json")
        signed = read(f / "grade.json")
        report = read(f / "analysis.json")
        assert paired["legacy"] == signed["total"] == report["legacy"]
        runs.append(
            dict(
                version=version,
                run=n,
                receipt=read(f / "timeline.json"),
                grade=signed,
                **paired,
                meta=report["meta"],
                split=report["by_family"],
                changes=report["examples"],
                note=read(d / "review.json"),
            )
        )
assert len(runs) == 6
from assay.recheck import check

trials = []
for trial in sorted((root / "assay").glob("?-?.json")):
    version, attempt, window, seq, valid, passed, checks = check(read(trial))
    trials.append(
        dict(
            label=f"{version} · {attempt} · R{window} #{seq}",
            valid=valid,
            passed=passed,
            checks=checks,
        )
    )
assert len(trials) == 4
for r, record in zip(
    runs[-2:], (root / "v3/exposure.jsonl").read_text().splitlines(), strict=True
):
    r["cash"] = json.loads(record)


runs[-2]["contrast"] = read(root / "v3/factors.json")


def export(x):
    return json.dumps(x, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


(root / "summary.json").write_text(
    export(
        [
            dict(
                version=r["version"],
                run=r["run"],
                original=r["legacy"],
                metrics=r["grade"]["metrics"],
                paired=r["combined"],
                by_family=r["split"],
                meta=r["meta"],
            )
            for r in runs
        ]
    )
    + "\n"
)
(root / "report.html").write_text(
    (root / "template.html")
    .read_text()
    .replace("__TRIALS__", export(trials))
    .replace("__DATA__", export(runs).replace("<", r"\u003c"))
)
