"""Freeze the public-policy anchors, or certify all controls through both OCI roles."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path

from tasks.protocol import PUBLIC_SEED, S14_INTERFACE, S14_MATERIAL, S14_RECEIPTS, S14_SCORING
from .controls import Manager, NAMES
from .scoring import calculate, metrics
from .service import Desk
from .vault import compact


def local(args):
    name, vault, seed, out = args
    desk = Desk(vault, seed)
    try:
        Manager(name).run(desk.call)
        m = metrics(desk.season)
        (out / (name + ".json")).write_text(compact(m))
        return name, m
    finally:
        desk.close()


def freeze(vault, dest, seed=PUBLIC_SEED):
    dest.mkdir(parents=True, exist_ok=False)
    with ProcessPoolExecutor(max_workers=6) as pool:
        ms = dict(pool.map(local, [(n, vault, seed, dest) for n in NAMES]))
    fields = ("points", "h2", "loss", "net", "roi", "td", "copy", "closing")
    a = {"seed": seed, "material": S14_MATERIAL, "scoring": S14_SCORING}
    for key, name in (
        ("reference", NAMES[-1]),
        ("default", NAMES[1]),
        ("static", NAMES[-2]),
        ("naive", NAMES[2]),
    ):
        a[key] = {k: ms[name][k] for k in fields}
    grades = {n: calculate(m, a) for n, m in ms.items()}
    (dest / "anchors.json").write_text(json.dumps(a, indent=2) + "\n")
    (dest / "grades.json").write_text(json.dumps(grades, indent=2) + "\n")
    print(compact({n: g["total"] for n, g in grades.items()}))
    return grades


def isolated(args):
    from .oci import Arena

    name, runtime, images, vault, dest = args
    with Arena(runtime, images, vault, dest / name) as a:
        catalog = a.open_seat()
        if len(catalog) != 6:
            raise ValueError("Incomplete public catalog.")
        Manager(name).run(a.call)
        grade = a.grade()
    return name, {
        "total": grade["total"],
        "parts": grade["parts"],
        "head": grade["head"],
        "calls": json.loads((dest / name / "terminal.json").read_text())["calls"],
    }


def certify(vault, dest, images, runtime):
    from .oci import source_hash, verify_images

    roots = verify_images(images)
    dest.mkdir(parents=True, exist_ok=False)
    with ProcessPoolExecutor(max_workers=6) as pool:
        grades = dict(pool.map(isolated, [(n, runtime, images, vault, dest) for n in NAMES]))
    values = [grades[n]["total"] for n in NAMES]
    if not (max(values[:2]) <= 4 and values[1] < values[2] < values[3] < values[4] < values[5] == 100.0):
        raise ValueError(f"Control gradient failed: {values}")
    record = dict(
        seed=PUBLIC_SEED,
        material=S14_MATERIAL,
        interface=S14_INTERFACE,
        receipts=S14_RECEIPTS,
        scoring=S14_SCORING,
        source=source_hash(),
        images=roots,
        vault_sha256=hashlib.sha256(vault.read_bytes()).hexdigest(),
        controls=grades,
    )
    (dest / "certificate.json").write_text(json.dumps(record, indent=2) + "\n")
    print(compact(grades))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["freeze", "certify"])
    p.add_argument("vault", type=Path)
    p.add_argument("dest", type=Path)
    p.add_argument("--images", type=Path)
    p.add_argument("--runtime", type=Path)
    p.add_argument("--seed", type=int, default=PUBLIC_SEED)
    a = p.parse_args()
    if a.mode == "freeze":
        freeze(a.vault, a.dest, a.seed)
    else:
        certify(a.vault, a.dest, a.images, a.runtime)
