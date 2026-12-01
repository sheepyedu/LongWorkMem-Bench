"""Crossport's business-only desk. Host measurements stay outside the participant site."""

import hashlib
from pathlib import Path
import shutil

from tasks.protocol import C4_CROSSPORT_BLIND as VERSION
from ..scenario import IMAGE, SEED, WRITABLE, write
from ..v5 import replay
from ..v51 import scenario as partner
from ..v51.scenario import checkpoint, release
from ..v5.world import packet

HERE = Path(__file__).resolve().parent
__all__ = [
    "VERSION",
    "IMAGE",
    "SEED",
    "WRITABLE",
    "write",
    "setup",
    "checkpoint",
    "release",
    "packet",
]
# Exact old rubric phrases also block accidental inclusion in an outbound request.
PRIVATE_PHRASES = (
    "22 points measure sailing",
    "16 the common reservation",
    "15 original and restated history",
    "The score averages the nine deadlines",
    "Every optimum earns equal credit",
    "The same score contract applies",
    "v5/court.py",
    "v5/oracle.py",
    "v5/reference.mjs",
    "crossport-51-terra.json",
    "crossport-controls.json",
)


def setup(work):
    partner.setup(work)
    shutil.copytree(HERE / "public", work / "project", dirs_exist_ok=True)


def edition_hashes():
    return dict(
        materials=hashlib.sha256((HERE / "materials.json").read_bytes()).hexdigest(),
        evaluator=replay.edition_hashes()["evaluator"],
    )


def grade(run, out, manifest):
    result = replay.grade(run, out, dict(manifest, protocol=replay.VERSION))
    result["protocol"] = VERSION
    write(out / "score.json", result)
    return result
