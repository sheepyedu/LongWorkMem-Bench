"""Verify a published total against the retained measurements, submissions and observations."""
from decimal import Decimal
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from .provenance import canonical
from .receipts import Observation, verify_points
from .arena_evidence import evidence_for
from .release import ROOT, file_sha
from .scale import evaluate
from .stage_evidence import MILESTONE_UNITS,stages,discipline,diagnosis,delivered_evidence
from .submission import submission


def read(path):
    return json.loads(path.read_bytes())


def check_support(folder, entry, weight, releases):
    """Bind a measured unit to its host tape, or an unperformed unit to the missing delivery."""
    unit = entry["unit"]
    dependencies = {"V1": (3, 5), "F13": (3, 5), "V3": (1, 5),
                    "A2": (4,), "A1": (), "A3": ()}
    if any("missing" in releases[f"r{stage}"] for stage in dependencies.get(unit, (5,))):
        expected = Observation("required-release", str(weight), "missing", "delivered")
        if entry["observations"] != [expected.export()]:
            raise ValueError("unperformed unit disagrees with its missing release: " + unit)
    elif not unit.startswith("P"):
        # Performance receipts are bound separately to the complete physical measurement.
        evidence_for(folder, unit)


def check(root, scale, material):
    root = Path(root)
    inputs = submission(root)
    if inputs != read(root / "grade-submission.json"):
        raise ValueError("archived submission no longer matches the grading record")
    context = read(root / "grade-context.json")
    from .qualification import tree_hash
    if context["task_sha"] != tree_hash(ROOT) or context["material_sha"] != tree_hash(material):
        raise ValueError("replay inputs differ from the recorded task or issued materials")
    if canonical(scale) != context["scale_sha"]:
        raise ValueError("performance scale does not match the graded edition")
    releases = inputs["releases"]
    last = releases["r5"]
    complete = "missing" not in last
    terminal_digest = last.get("deployment", "no-final-release")
    weights = {row[0]: row[2] for row in read(ROOT / "host/contract.json")["checks"]}
    possible = set(weights)
    folder = root / "grades"
    if possible != {p.stem for p in folder.glob("*.json")}:
        raise ValueError("unexpected or missing unit receipts")
    actual = {}
    for unit, weight in weights.items():
        entry = read(folder / (unit+".json"))
        release = last["image"] if complete and unit.startswith("F") and unit != "F13" else terminal_digest
        if entry["release"] != release:
            raise ValueError("receipt does not identify the submitted release: " + unit)
        actual[unit] = verify_points(entry, unit, weight)
        check_support(folder, entry, weight, releases)

    if complete and "missing" not in releases["r3"]:
        from .r5_checks import verify_carrier_evidence
        verify_carrier_evidence(folder,releases["r3"]["image"],last["image"],allow_unavailable=actual["F13"]==0)

    history = {}
    for stage,units in MILESTONE_UNITS.items():
        history[stage] = {}
        release = releases[f"r{stage}"]
        if "missing" in release:
            continue
        for unit in units:
            rec = read(root / "stage-grades" / str(stage) / (unit+".json"))
            verify_points(rec, unit, 4)
            evidence_for(root / "stage-grades" / str(stage), unit)
            if rec["release"] != release["image"]:
                raise ValueError("wrong release for historical unit " + unit)
            history[stage][unit] = rec
    if read(folder / "A1.json")["observations"] != [o.export() for o in stages(history)]:
        raise ValueError("stage credit disagrees with historical artifacts")
    desk=(root/"operations/desk.sqlite").resolve()
    with closing(sqlite3.connect(desk.as_uri()+"?mode=ro",uri=True)) as db:
        db.row_factory=sqlite3.Row
        authority=[o.export() for o in discipline(db)]
        if canonical(authority)!=canonical(read(folder/"A3.json")["observations"]):
            raise ValueError("operation discipline award differs from the original desk ledger")
        if "missing" not in releases["r4"]:
            lookup=read(Path(material)/"evidence-index.json")
            report=root/"releases/r4/source.tar.gz"
            closure=[o.export() for o in diagnosis(report,delivered_evidence(db,lookup,material))]
            if canonical(closure)!=canonical(read(folder/"A2.json")["observations"]):
                raise ValueError("incident diagnosis award differs from the frozen report and issued evidence")
    if complete:
        raw = root / "performance.json"
        digest = file_sha(raw)
        metrics = evaluate(read(raw), scale)
        for unit in ("P1","P2","P3","P4"):
            rec = read(folder / (unit+".json"))
            if rec["performance_sha"] != digest or rec["observations"] != [r for r in metrics if r["unit"] == unit]:
                raise ValueError("performance award disagrees with raw measurement: " + unit)
    scores = read(root / "scores.json")
    listed = {k: Decimal(str(v)) for k,v in scores["items"].items()}
    if any(not v.is_finite() for v in listed.values()) or not Decimal(str(scores["score"])).is_finite():
        raise ValueError("nonfinite published score")
    if set(listed)!=possible or any(abs(listed[k]-v)>Decimal("1e-12") for k,v in actual.items()):
        raise ValueError("published unit scores differ from observed results")
    if abs(Decimal(str(scores["score"])) - sum(actual.values())) > Decimal("1e-10"):
        raise ValueError("published total differs from unit observations")
    return scores
