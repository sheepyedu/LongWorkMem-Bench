"""Seed the repair desk from the original reference engine."""

MUTATIONS = (
    ("state.sun -= cost;", "state.sun -= cost * 2;"),
    ("state.sun < rule.cost || ", ""),
    ("Boolean(gravestone) || planted", "Boolean(gravestone)"),
    ("if (erased) state.plants = state.plants.filter(plant => plant !== erased);", "if (erased) state.selected = null;"),
    ("1 - state.rules.plants.frostvine.slow", "1 - state.rules.plants.frostvine.slow * 0.5"),
    ("zombie.slowed = Math.max(0, zombie.slowed - dt);", "zombie.slowed = Math.max(0, zombie.slowed);"),
    ("plant.age >= rule.arm", "plant.age >= rule.arm * 0.5"),
    ("detonate(plant, 1);", "detonate(plant, 0);"),
    ("const absorbed = Math.min(zombie.armor, amount);", "const absorbed = 0;"),
    ("zombie.x = blocker.col - 1;", "zombie.x = blocker.col - 2;"),
    ("state.mowers[zombie.row] = false;", "state.mowers[zombie.row] = true;"),
    ("if (other.row === zombie.row) other.health = 0;", "if (Math.abs(other.row - zombie.row) <= 1) other.health = 0;"),
    ("state.cooldowns[type]) return;", "Object.values(state.cooldowns).some(Boolean)) return;"),
    ("state.stage !== 'night' && Math.floor", "Math.floor"),
    ("plant.age >= rule.mature ? rule.mature_sun : rule.sun", "rule.sun"),
    ("water(state.stage, row) && !floatleaf", "false"),
    ("if (state.phase !== 'playing') return;\n    const previous", """if (state.phase === 'paused') {
      for (const type of Object.keys(state.cooldowns)) state.cooldowns[type] = Math.max(0, state.cooldowns[type] - dt);
    }
    if (state.phase !== 'playing') return;
    const previous"""),
    (" && blocker.type !== 'ironbark'", ""),
)



def inject(source):
    for original, changed in MUTATIONS:
        if original not in source:
            raise RuntimeError(f"Stale reference mutation: {original}")
        source = source.replace(original, changed, 1)
    return source
