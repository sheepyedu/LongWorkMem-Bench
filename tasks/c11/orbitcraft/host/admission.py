"""Bind the blind launch to an accepted, content-addressed release and case vault."""

from pathlib import Path
from hashlib import sha256
import json
from tasks.native_platform import engine, images
from .artifacts import sha
from .measurement import SEAT, REFEREE
from ..author.calibrate import jobs
from ..author.contract import ITEMS

GATES = {
    "physics",
    "rubric",
    "geometry",
    "worksite",
    "profile_and_seal",
    "pilot",
    "certificates",
    "anchors",
    "historical_pairs",
    "historical_replay",
    "linux_control_scores",
    "format_faults",
    "isolation",
}


def digest(x):
    return sha256(
        json.dumps(x, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def fingerprint(deck, vault, checker):
    files = []
    for n in range(1, 6):
        for suffix in ("json", "tar.gz"):
            p = deck / f"r{n}.{suffix}"
            files.append(("deck/" + p.name, sha(p)))
    for ns, g, i in jobs():
        c = vault / ns / g / f"{i:03}"
        parts = [
            "mission.gz",
            "physical.gz",
            "receipt.json",
            "linux-anchors.json",
            "dual.json",
        ]
        if ns == "blind" and g in "EF":
            parts.append("opportunities.json")
        for name in parts:
            p = c / name
            files.append((str(p.relative_to(vault)), sha(p)))
    for p in sorted((vault / "scope").rglob("*")):
        if p.is_file():
            files.append((str(p.relative_to(vault)), sha(p)))
    package = Path(__file__).resolve().parents[1]
    src = []
    for folder in ["author", "host", "assets", "public"]:
        for p in sorted((package / folder).rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
                src.append((str(p.relative_to(package)), sha(p)))
    for p in (package / "run.py", package / "claude.py", package / "Dockerfile"):
        src.append((p.name, sha(p)))
    task_root = package.parents[1]
    for name in (
        "codex_client.py",
        "codex_trace.py",
        "w1/claude.py",
        "w1/gateway.py",
        "s4/tools.py",
        "s10/claude.py",
        "c4/v52/claude.py",
    ):
        src.append((f"tasks/{name}", sha(task_root / name)))
    src.append(("tasks/native_platform.py", sha(task_root / "native_platform.py")))
    runtime = engine()
    imgs = images({name: name for name in (SEAT, REFEREE)}, platform=runtime["platform"])
    return dict(
        dependencies=digest(files),
        implementation=digest(src),
        verifier=sha(checker),
        images=imgs,
        native_runtime=runtime,
        cases=len(list(jobs())),
        scoring_units=len(ITEMS),
    )


def verify_admission(path, deck, vault, checker):
    admission = json.loads(path.read_bytes())
    if set(admission.get("gates", {})) != GATES:
        raise ValueError("Missing admission evidence")
    for name, receipt in admission["gates"].items():
        if receipt.get("pass") is not True:
            raise ValueError("Acceptance did not pass: " + name)
        p = path.parent / receipt["file"]
        if sha(p) != receipt["sha256"]:
            raise ValueError("Changed acceptance receipt: " + name)
    current = fingerprint(deck, vault, checker)
    if current != admission.get("frozen"):
        raise ValueError(
            "Releases, checker, cases, images or scoring source changed after acceptance"
        )
    return dict(sha256=sha(path), frozen=current)
