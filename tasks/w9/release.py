"""Build a content-bound receipt only after both functional and calibration gates pass."""

import json
from pathlib import Path
import subprocess
import sys
from openpyxl import load_workbook
from .acceptance import independent_totals, macro, text_diagnostics
from .controls import RANGES, trial
from .flow import advance, digest, init, save, seal
from .materials import paths, plan, TOTAL
from .run import fingerprint, image_id, verify_mount
from .workbook import probe
from .office import operate
from .briefs import submission


def inventory(work):
    result = {}
    signal = 0
    for i in plan():
        p = work / paths(i)
        if i["ext"] == "xlsx":
            b = load_workbook(p, read_only=True, data_only=True)
            size = sum(s.max_row - 1 for s in b)
            if len(b.sheetnames) != 4:
                raise ValueError("Incomplete office pack")
            # A workbook contains both narrative row labels and meaningful numeric fields.
            lexical = sum(
                len(str(x).split())
                for sh in b
                for row in sh.values
                for x in row
                if x is not None
            )
            b.close()
        elif i["ext"] == "csv":
            import csv

            with p.open() as f:
                rows = list(csv.reader(f))
                size = len(rows) - 1
                lexical = sum(len(x.split()) for row in rows for x in row)
        else:
            size = lexical = len(p.read_text().split())
        result.setdefault(i["ext"], []).append(size)
        if i["group"] == "decision":
            signal += lexical
    import numpy as np

    return {
        ext: dict(
            count=len(values),
            total=sum(values),
            quartiles=list(map(float, np.percentile(values, [25, 50, 75, 90, 100]))),
        )
        for ext, values in result.items()
    }, signal


def accept(root):
    root.mkdir(parents=True, mode=0o700, exist_ok=False)
    run = root / "mount-control"
    gate = dict(passed=False, fingerprint=fingerprint(), image=image_id())

    def record(name, value, ok):
        gate[name] = value
        save(root / "acceptance.json", gate)
        if not ok:
            raise RuntimeError(
                f"Offline acceptance failed: {name}. See {root / 'acceptance.json'}"
            )
        print("PASS", name, flush=True)

    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "tasks/w9/tests",
        "tests/test_public_protocol.py",
    ]
    tests = subprocess.run(
        cmd, cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True
    )
    record("regression", tests.stdout + tests.stderr, tests.returncode == 0)
    init(run)
    manifest = []
    observed = []
    for t in range(1, 10):
        advance(run, t)
        verify_mount(run, t)
        ids = json.loads((run / "releases" / f"{t:02}.json").read_text())
        manifest.append(len(ids))
        for c in ("board", "vp_ops"):
            cursor = 0
            transcript_words = 0
            while cursor is not None:
                page = operate(run, t, "read_stream", {"channel": c, "cursor": cursor})
                transcript_words += len(page["text"].split())
                cursor = page["next_cursor"]
            observed.append(transcript_words)
        seal(run, t)
    record("nine_docker_releases", manifest, tuple(manifest) == TOTAL)
    formats, signal = inventory(run / "work")
    record(
        "office_corpus",
        dict(
            formats=formats,
            hearing_words=observed,
            decision_words_including_cells_and_hearings=signal + sum(observed),
            rebuttal_words=[len(submission(j).split()) for j in range(3)],
        ),
        sum(v["count"] for v in formats.values()) == 440
        and formats["xlsx"]["total"] == 18000
        and formats["csv"]["total"] == 16200
        and len(observed) == 18
        and min(observed) > 1100
        and min(len(submission(j).split()) for j in range(3)) >= 1950,
    )
    text = text_diagnostics(run / "work")
    record("document_leakage_and_clustering", text, text["passed"])
    signals = macro()
    record("monthly_changepoints", signals, all(r["passed"] for r in signals))
    differences = independent_totals()
    record("independent_cent_reconciliation", differences, not differences)
    campaigns = {}
    atom_scores = {}
    for name, (lo, hi) in RANGES.items():
        path = root / name
        result = trial(path, name)
        campaigns[name] = dict(
            score=result["total"], expected=[lo, hi], groups=result["groups"]
        )
        save(root / "controls.json", campaigns)
        if name in ("reference_expert", "blank"):
            atom_scores[name] = result["atoms"]
        record("control_" + name, campaigns[name], lo <= result["total"] <= hi)
    gold = atom_scores["reference_expert"]
    blank = atom_scores["blank"]
    maxima = {
        g: round(sum(a["available"] for a in gold if a["group"] == g), 7)
        for g in ("M1", "M2", "M3", "M4", "M5", "M6")
    }
    record(
        "scoring_contract",
        dict(
            atoms=len(gold),
            maxima=maxima,
            workbook_cells=len(
                [r for r in gold if r["check"].startswith("sensitivity.")]
            ),
        ),
        maxima == dict(M1=27, M2=17, M3=10, M4=12, M5=24, M6=10)
        and len(gold) == len(blank)
        and all(
            a["check"] == b["check"]
            and a["earned"] == a["available"]
            and b["earned"] == 0
            for a, b in zip(gold, blank)
        ),
    )
    # Mutate a valid submission and verify fallbacks against real Calc, not cached formulas.
    from tempfile import TemporaryDirectory

    with TemporaryDirectory(dir=root) as tmp:
        folder = Path(tmp)
        p = folder / "renamed.xlsx"
        import shutil

        shutil.copyfile(
            root / "reference_expert/snapshots/09/out/restated_model.xlsx", p
        )
        values, err = probe(folder)
        record("alternate_workbook_name", len(values), not err and len(values) == 16)
        p.rename(folder / "restated_model.xlsx")
        (folder / "restated_model.xlsx").write_text("incomplete office upload")
        values, err = probe(folder)
        record("invalid_workbook_isolation", err, bool(err) and not values)
    replay_path = root / "reference_expert"
    from .grade import grade

    replayed = grade(replay_path)
    record(
        "independent_replay",
        digest(replay_path / "grade.json"),
        replayed == json.loads((replay_path / "grade.json").read_text()),
    )
    gate["passed"] = True
    save(root / "acceptance.json", gate)
