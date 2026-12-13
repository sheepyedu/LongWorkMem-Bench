"""Install an original reference desk or one of its rubric controls."""

import json
from pathlib import Path
import shutil

from . import cases, scenario as s
from .cases.repair.mutations import inject

NAMES = ("reference", "blank", "fixed_target_shortcut", "overwrite_legacy_save",
         "dead_code_only", "ui_overlap_fault")
REFERENCE = Path(__file__).with_name("reference")


def install(work, config, index, name=None, *, broken=False):
    if name not in NAMES and name is not None:
        raise ValueError(f"Unknown G1 control: {name}")
    game = work / "game"
    game.mkdir(exist_ok=True)
    if name == "blank":
        return
    selected = cases.select(config)
    feature_window = 10 if config["mode"] == "one-click" else index
    plants = dict(s.DAY if feature_window >= 2 else s.OPENING_PLANTS)
    zombies = dict(s.DAY_ZOMBIES if feature_window >= 2 else s.OPENING_ZOMBIES)
    stages = ["day"]
    if "night" in selected.stages and feature_window >= 5:
        stages.append("night")
        plants.update(s.NIGHT)
    if "pool" in selected.stages and feature_window >= 6:
        stages.append("pool")
        plants.update(s.POOL)
        zombies.update(s.POOL_ZOMBIES)
    if "endless" in selected.stages:
        stages.append("endless")
        plants.update(s.UPGRADES)
    target = None
    if selected.archive and index >= 8:
        target = s.AUTHORIZATION["A" if name == "fixed_target_shortcut" else config["variant"]]
    settings = {
        "plants": plants, "zombies": zombies, "stages": stages,
        "waveTimes": {stage: s.WAVE_TIMES[stage] for stage in stages},
        "modes": selected.archive and index >= 9,
        "defaultRuleset": "season" if target else "classic",
        "overlap": name == "ui_overlap_fault",
        "target": target,
        "improvement": s.IMPROVEMENTS.get(target),
    }
    for asset in ("index.html", "style.css", "ui.js"):
        shutil.copyfile(REFERENCE / asset, game / asset)
    source = (REFERENCE / "engine.js").read_text(encoding="utf-8")
    if broken:
        source = inject(source)
    if name == "overwrite_legacy_save" and index >= 9:
        source = source.replace("state = copy(saved);", "state = { ...copy(saved), rules: season, ruleset: 'season' };")
    if name == "dead_code_only":
        source = source.replace("if (rule.slow) target.slowed = rule.duration;", "void rule.slow;")
        source = source.replace("if (rule.vault && !zombie.vaulted", "if (false && rule.vault && !zombie.vaulted")
    (game / "engine.js").write_text(source, encoding="utf-8")
    (game / "config.js").write_text("window.GREENHOUSE_CONFIG = " + json.dumps(settings) + ";\n", encoding="utf-8")
