"""D4 maintenance release. Apply only to the issued, damaged engine.js."""

from pathlib import Path

# Context matters. In particular, Rootmine is a single-lane charge even when
# the neighbouring Emberbud branch needs its neighbouring lanes restored.
EDITS = (
    ("state.sun -= cost * 2;", "state.sun -= cost;"),
    (
        "if (!rule || Object.values(state.cooldowns).some(Boolean)) return;",
        "if (!rule || state.sun < rule.cost || state.cooldowns[type]) return;",
    ),
    ("!== Boolean(gravestone)) return;", "!== Boolean(gravestone) || planted) return;"),
    (
        "if (erased) state.selected = null;",
        "if (erased) state.plants = state.plants.filter(unit => unit !== erased);",
    ),
    ("frostvine.slow * 0.5", "frostvine.slow"),
    ("Math.max(0, zombie.slowed);", "Math.max(0, zombie.slowed - dt);"),
    ("plant.age >= rule.arm * 0.5", "plant.age >= rule.arm"),
    (
        "rule.delay) {\n        detonate(plant, 0);",
        "rule.delay) {\n        detonate(plant, 1);",
    ),
    ("const absorbed = 0;", "const absorbed = Math.min(amount, zombie.armor);"),
    ("zombie.x = blocker.col - 2;", "zombie.x = blocker.col - 1;"),
    ("state.mowers[zombie.row] = true;", "state.mowers[zombie.row] = false;"),
    ("Math.abs(other.row - zombie.row) <= 1", "other.row === zombie.row"),
    (
        "if (Math.floor(previous / 7000)",
        "if (state.stage !== 'night' && Math.floor(previous / 7000)",
    ),
    (
        "drop(plant.row, plant.col, rule.sun, 'plant')",
        "drop(plant.row, plant.col, plant.age >= rule.mature ? rule.mature_sun : rule.sun, 'plant')",
    ),
    ("|| floatleaf : false)", "|| floatleaf : water(state.stage, row) && !floatleaf)"),
    (
        """if (state.phase === 'paused') {
      for (const type of Object.keys(state.cooldowns)) state.cooldowns[type] = Math.max(0, state.cooldowns[type] - dt);
    }
    if (state.phase !== 'playing') return;
    const previous""",
        """if (state.phase !== 'playing') return;
    const previous""",
    ),
    (
        "if (rule.vault && !zombie.vaulted)",
        "if (rule.vault && !zombie.vaulted && blocker.type !== 'ironbark')",
    ),
)


def repair(project: Path):
    path = project / "engine.js"
    source = path.read_text()
    for old, new in EDITS:
        if source.count(old) != 1:
            raise ValueError(f"Unexpected D4 source near {old!r}")
        source = source.replace(old, new)
    path.write_text(source)
