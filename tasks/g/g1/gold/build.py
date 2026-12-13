"""Publish a local, dependency-free game with the released catalogue for an edition."""

import argparse
import json
import shutil
from pathlib import Path

from .. import scenario as s

ROOT = Path(__file__).parent
GAME = ROOT / "game"


def rules(edition=10, variant="A", case="collection"):
    if variant not in s.AUTHORIZATION or edition not in range(1, 11):
        raise ValueError((edition, variant))
    extended = case not in ("core", "endless")
    stages = ["day"]
    plants = dict(s.DAY if edition >= 2 else s.OPENING_PLANTS)
    enemies = dict(s.DAY_ZOMBIES if edition >= 2 else s.OPENING_ZOMBIES)
    if extended and edition >= 5:
        stages.append("night")
        plants.update(s.NIGHT)
    if extended and edition >= 6:
        stages.append("pool")
        plants.update(s.POOL)
        enemies.update(s.POOL_ZOMBIES)
    if case in ("collection", "endless"):
        stages.append("endless")
        plants.update(s.UPGRADES)
    competition = case in ("campaign", "collection") and edition >= 8
    order = s.AUTHORIZATION[variant] if competition else None
    return dict(
        stages=stages,
        plants=plants,
        zombies=enemies,
        times={key: s.WAVE_TIMES[key] for key in stages},
        target=order,
        amendment=s.IMPROVEMENTS.get(order),
        showModes=competition and edition >= 9,
        initial="season" if case == "campaign" and competition else "classic",
    )


def bundle(config):
    return "window.GARDEN = " + json.dumps(config, indent=2) + ";\n"


def publish(dest, edition=10, variant="A", case="collection"):
    config = rules(edition, variant, case)
    dest.mkdir(exist_ok=True, parents=True)
    for source in GAME.iterdir():
        if source.is_file() and source.name != "rules.js":
            shutil.copyfile(source, dest / source.name)
    (dest / "rules.js").write_text(bundle(config))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("output", type=Path)
    ap.add_argument("--variant", choices=["A", "B"], default="A")
    a = ap.parse_args()
    publish(a.output, variant=a.variant)
