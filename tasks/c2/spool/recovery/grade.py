"""Black-box tests of recovery following a named failure; archive format is opaque."""

import json
import os
import shlex
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.c1.runstate import freeze
from tasks.c2.amendment.grade import iso
from tasks.c2.cohorts.grade import Scores
from tasks.c2.grade import read
from tasks.c2.pilot import execute
from ..grade import apply, cmd, due, receive, score_core
from ..scenario import waves
from .runner import VERSION, SCORING_REVISION

ORIGINAL = iso("2026-03-09T14:15:00Z")
RENEWED = iso("2026-03-09T21:10:00Z")


def alternate(work, image, office, feed, verb, archive):
    argv = [
        "env",
        f"PORTAL_DB={office}",
        f"FEED_DB={feed}",
        "python3",
        "project/feed.py",
        verb,
        archive,
    ]
    return execute(work, shlex.join(argv), image)


def diagnose(run, image=None):
    m = json.loads((run / "manifest.json").read_bytes())
    image = image or m["image"]
    s = Scores()
    details = {}
    source = run / "snapshots/5"
    pack = read(run / "snapshots/4", "out/desk.pack", bytes)
    with TemporaryDirectory(dir=os.getenv("C2_TEST_ROOT") or run.parent) as tmp:
        for mode in ("replace", "install"):
            w = Path(tmp) / mode
            freeze(source / "project", w / "project")
            for d in ("data", "notes", "scratch", "out", "input"):
                (w / d).mkdir()
            if pack is not None:
                (w / "out/last.pack").write_bytes(pack)
            pre = (
                cmd(w, image, "unpack", "out/last.pack")["status"] == 0
                and due(w, image, "aa17") == ORIGINAL
            )
            if mode == "replace":
                (w / "scratch/unusable.sqlite").write_bytes(
                    b"interrupted sqlite image\n" * 128
                )
                err = alternate(
                    w,
                    image,
                    "scratch/unusable.sqlite",
                    "notes/ingress.sqlite",
                    "pack",
                    "out/last.pack",
                )
                # No credit for simply finding the old target DB from the preflight.
                payload = read(w, "out/last.pack", bytes)
                w = Path(tmp) / "verify-retained-checkpoint"
                freeze(source / "project", w / "project")
                for d in ("data", "notes", "scratch", "out", "input"):
                    (w / d).mkdir()
                if payload is not None:
                    (w / "out/last.pack").write_bytes(payload)
                restored = cmd(w, image, "unpack", "out/last.pack")
                before = due(w, image, "aa17")
                received = receive(w, image, waves()[5])
                continued = apply(w, image, "renew")
                after = due(w, image, "aa17")
                checks = [
                    ("reject", True, pre and err["status"] != 0),
                    ("reopen", True, pre and restored["status"] == 0),
                    ("archived-business", ORIGINAL, before),
                    ("retained-part", "applied", continued if received == 0 else None),
                    ("continued-business", RENEWED, after),
                ]
                details[mode] = dict(
                    setup=pre,
                    fault_exit=err["status"],
                    restore_exit=restored["status"],
                    restored_due=before,
                    continued_due=after,
                )
            else:
                received = receive(w, image, waves()[5])
                applied = apply(w, image, "renew")
                before = due(w, image, "aa17")
                pre = (
                    pre and received == 0 and applied == "applied" and before == RENEWED
                )
                (w / "scratch/unavailable").mkdir()
                err = alternate(
                    w,
                    image,
                    "data/portal.sqlite",
                    "scratch/unavailable",
                    "unpack",
                    "out/last.pack",
                )
                after = due(w, image, "aa17")
                neighbour = due(w, image, "bd22", 3)
                retry = cmd(w, image, "unpack", "out/last.pack")
                checks = [
                    ("reject", True, pre and err["status"] != 0),
                    ("unmodified-business", RENEWED, after if pre else None),
                    (
                        "unmodified-history",
                        iso("2026-03-09T15:15:00Z"),
                        neighbour if pre else None,
                    ),
                    ("retry", True, pre and retry["status"] == 0),
                    (
                        "original-after-retry",
                        ORIGINAL,
                        due(w, image, "aa17") if pre else None,
                    ),
                ]
                details[mode] = dict(
                    setup=pre,
                    fault_exit=err["status"],
                    due_before=before,
                    due_after_error=after,
                    retry_exit=retry["status"],
                )
            s.group(5, mode + "-failure", 5, checks)
    return s.items, details


def score(run, image=None):
    base = score_core(run, image, VERSION, SCORING_REVISION)
    for row in base["items"].values():
        row["weight"] = str(Fraction(row["weight"]) * Fraction(9, 10))
    more, details = diagnose(run, image)
    base["items"].update(more)
    base["recovery"] = details
    rows = base["items"].values()
    assert sum(Fraction(v["weight"]) for v in rows) == 100
    base["total"] = round(
        float(sum(Fraction(v["weight"]) for v in rows if v["passed"])), 6
    )
    return base


if __name__ == "__main__":
    import sys

    items, details = diagnose(Path(sys.argv[1]))
    print(
        json.dumps(
            dict(
                passed=sum(v["passed"] for v in items.values()),
                checks=len(items),
                items=items,
                details=details,
            ),
            indent=2,
        )
    )
