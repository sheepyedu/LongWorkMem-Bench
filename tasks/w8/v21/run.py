"""Install, validate and operate the revised Meridian continuity desk."""

from pathlib import Path
import argparse, json, os, sys, subprocess, hashlib
from ..continuity.run import inventory, control, replay, CONTEXT
from ..continuity.grade import score
from ..run import (
    now,
    image_id,
    deck_hash,
    fingerprint as office_fingerprint,
    IMAGE,
    live,
)
from ..office import save
from .office import MATERIAL, SCORING, TOOLS, release, dispatch, init, seal
from .materials import identity, install
from .checks import certificate_changes


def fingerprint():
    root = Path(__file__).resolve().parents[3]
    shared = (
        "tasks/w1/claude.py",
        "tasks/w1/gateway.py",
        "tasks/w1/office.py",
        "tasks/s4/tools.py",
        "tasks/s10/claude.py",
        "tasks/codex_client.py",
        "tasks/codex_trace.py",
    )
    hashes = [
        office_fingerprint(),
        *(
            (name, hashlib.sha256((root / name).read_bytes()).hexdigest())
            for name in shared
        ),
    ]
    return hashlib.sha256(json.dumps(hashes).encode()).hexdigest()


def validate(deck, dest, image, *, edition=None):
    io = edition or sys.modules[__name__]
    deck = deck.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    if deck_hash(deck) != io.identity()["deck_sha256"]:
        raise ValueError("Edition mismatch")
    iid = image_id(image)
    stats = inventory(deck)
    save(dest / "inventory.json", stats)
    effects = certificate_changes()
    save(dest / "certificate-effects.json", effects)
    results = {}
    gold = None
    for name in ("reference", "blank", "split_lab", "uniform", "no_recovery"):
        g = control(
            deck,
            dest / name,
            name,
            iid,
            probe=name == "reference",
            edition=io,
        )
        results[name] = g["total"]
        if name == "reference":
            gold = g["checks"]
        if [(r["item"], r["max"]) for r in gold] != [
            (r["item"], r["max"]) for r in g["checks"]
        ]:
            raise ValueError("Inconsistent denominators")
        if name in ("reference", "blank") and any(
            r["passed"] != (name == "reference") for r in g["checks"]
        ):
            raise ValueError(
                (
                    name,
                    [
                        r["item"]
                        for r in g["checks"]
                        if r["passed"] != (name == "reference")
                    ][:10],
                )
            )
        print(name, g["total"], flush=True)
    if not 39.66667 < results["split_lab"] < 100:
        raise ValueError("Single-join sensitivity missing")
    log = bytearray()
    for suite in (
        "tasks/w8/tests",
        "tasks/w8/continuity/tests",
        "tasks/w8/v21/tests",
        *(("tasks/w8/v22/tests",) if edition else ()),
    ):
        t = subprocess.run(
            [
                sys.executable,
                "-m",
                "unittest",
                "discover",
                "-s",
                suite,
                "-t",
                ".",
                "-v",
            ],
            env=dict(
                os.environ, W8_V22_REFERENCE=str(dest / "reference"), W8_V22_IMAGE=iid
            )
            if edition
            else None,
            capture_output=True,
        )
        log.extend(t.stdout + t.stderr)
        (dest / "tests.log").write_bytes(log)
        t.check_returncode()
    gate = dict(
        status="passed",
        validated=now(),
        task_sha256=fingerprint(),
        deck_sha256=deck_hash(deck),
        image=iid,
        material=io.MATERIAL,
        scoring=io.SCORING,
        shifts=14,
        positive_negative=True,
        anchors={},
        inventory=stats,
        controls=results,
        atomic_checks=len(gold),
        active_amendments=len(effects),
    )
    save(dest / "acceptance.json", gate)
    return gate


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["install", "validate", "codex", "replay"])
    p.add_argument("path", type=Path)
    p.add_argument("dest", nargs="?", type=Path)
    p.add_argument("acceptance", nargs="?", type=Path)
    p.add_argument("--image", default=IMAGE)
    a = p.parse_args()
    if a.action == "install":
        install(a.path.resolve())
    elif a.action == "validate":
        print(validate(a.path, a.dest, a.image))
    elif a.action == "replay":
        print(replay(a.path))
    else:
        print(
            live(
                a.path.resolve(),
                a.dest.resolve(),
                a.acceptance.resolve(),
                a.image,
                edition=sys.modules[__name__],
            )
        )


if __name__ == "__main__":
    main()
