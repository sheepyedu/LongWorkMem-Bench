"""Rebuild the exact offline campaign and its admission evidence from the repository."""

import argparse, gzip, json, os, shutil, subprocess, sys, tarfile, tempfile
from pathlib import Path
from ..host.artifacts import docker
from ..host.measurement import SEAT, profile_preflight
from . import release, check_deck

HERE = Path(__file__).resolve().parents[1]


def command(module, *args):
    subprocess.run([sys.executable, "-m", module, *map(str, args)], check=True)


def compile_sources(root):
    profile_preflight()
    for target, name in (
        ("verify.cpp", "verify"),
        ("reference.cpp", "dispatch"),
        ("long_witness.cpp", "long-witness"),
    ):
        subprocess.run(
            [
                os.environ.get("CXX", "c++"),
                "-std=c++20",
                "-O2",
                str(HERE / "author" / target),
                "-o",
                str(root / name),
            ],
            check=True,
        )
    deck = root / "deck-locked"
    if not deck.exists():
        release.author_deck(HERE / "assets", deck)
    check_deck.check(deck, HERE / "assets", root / "preflight")
    command(
        "tasks.c11.orbitcraft.author.check_practice",
        deck,
        root / "verify",
        root / "preflight/practice.json",
    )
    for old, new in (("r5-policy.tsv", "policy.tsv"), ("catalog.tsv", "catalog.tsv")):
        shutil.copy2(root / "preflight" / old, root / new)
    linux = root / "linux-reference"
    linux.mkdir(exist_ok=True)
    for n in ("policy.tsv", "catalog.tsv"):
        shutil.copy2(root / n, linux / n)
    docker(
        "run",
        "--rm",
        "--network",
        "none",
        "-u",
        "0",
        "-v",
        f"{HERE}:/code:ro",
        "-v",
        f"{linux}:/out",
        SEAT,
        "g++",
        "-g",
        "-O2",
        "-fno-omit-frame-pointer",
        "-std=c++20",
        "/code/author/reference.cpp",
        "-o",
        "/out/solve",
    )


def calibrate(root, workers):
    vault = root / "vault"
    checker = root / "verify"
    from .frozen import unpack, reproduce

    unpack(HERE / "assets/operations-v2.tar.gz", vault)
    reproduce(
        HERE / "assets",
        root,
        vault,
        root / "preflight/cold-inputs.json",
        workers,
        materialize=True,
    )
    command("tasks.c11.orbitcraft.author.fleet_checks", HERE / "assets", checker, vault / "scope")
    command("tasks.c11.orbitcraft.author.check_scope", vault / "scope", root / "dispatch", checker)
    command(
        "tasks.c11.orbitcraft.author.validate_vault",
        vault,
        checker,
        root / "preflight/vault.json",
        "--workers",
        workers,
    )
    command("tasks.c11.orbitcraft.author.pilot", HERE / "assets", root, root / "core-pilot")


def controls(root):
    vault = root / "vault"
    checker = root / "verify"
    deck = root / "deck-locked"
    command("tasks.c11.orbitcraft.tests.resource_faults", root / "faults", checker)
    command("tasks.c11.orbitcraft.tests.live_desk", root / "desk-verified", deck, vault, checker)
    for mode, name in (
        ("starter", "starter"),
        ("blind-sa", "blind-sa"),
        ("single-shell", "polar"),
        ("reference", "legit"),
    ):
        run = root / ("legit-locked" if mode == "reference" else name + "-controls")
        args = ["--exercise-profiles"] if mode == "reference" else []
        command(
            "tasks.c11.orbitcraft.author.control_campaign", mode, run, deck, vault, checker, *args
        )
        command("tasks.c11.orbitcraft.grade", run, vault, checker, root / "grades" / name)

    command(
        "tasks.c11.orbitcraft.author.router_evidence", root / "ablation-extreme", vault, checker
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("step", choices=("prepare", "calibrate", "controls", "admit"))
    p.add_argument("root", type=Path)
    p.add_argument("--workers", type=int, default=2)
    a = p.parse_args()
    root = a.root.resolve()
    root.mkdir(exist_ok=True, parents=True)
    if a.step == "prepare":
        compile_sources(root)
    elif a.step == "calibrate":
        calibrate(root, a.workers)
    elif a.step == "controls":
        controls(root)
    else:
        command(
            "tasks.c11.orbitcraft.author.accept",
            root,
            root / "deck-locked",
            root / "vault",
            root / "verify",
            root / "acceptance",
        )


if __name__ == "__main__":
    main()
