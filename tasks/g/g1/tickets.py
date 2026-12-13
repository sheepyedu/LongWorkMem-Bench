"""English work-order building blocks shared by the plant-defense cases."""

import json

from . import scenario as s

CONTRACT = """### Browser and inspection contract

Deliver a self-contained game at game/index.html. It must work offline at 1280×800 and 820×640. Use zero-based coordinates, original presentation and a single simulation for the player UI and the inspection interface.

Expose window.__PVZ_DEBUG__ with:
- getState() returning plain JSON. Fields as features become available: stage (day, night, pool, endless), phase (menu, playing, paused, won, lost), rows, cols, sun, elapsed, wave, waveCount, speed, ruleset (classic or season), muted, selected, plants, zombies, sunDrops, mowers, cooldowns, gravestones, rules, unlocked. Timers use milliseconds. Column 0 is centered at x=0. Movement speeds use columns per second.
- setSeed(seed) and step(ms) give deterministic input and time. With step, omit real-time simulation during inspection. Without step the evaluator advances the browser clock.
- loadScenario(partial) starts a fresh match, applies supplied fields and resumes the normal engine. Plant fields: id, type, row, col, health, age, asleep. Zombie fields: id, type, row, x, health, armor, slowed, vaulted, diving. Sun-drop fields: id, row, col, value, source (sky or plant). Gravestones use row and col. mowers is one boolean per lane. cooldowns maps plant IDs to milliseconds. Support sun, wave, elapsed and speed overrides. wave=0 disables spawning without pausing the rest of the game.
- exportSave() returns JSON or a JSON string; importSave(save) accepts the same representation. The saved rules, board, timers and random state control the restored match. Reject invalid saves without changing the active match.

Expose controls through [data-command=start|restart|pause|shovel|mute|speed], [data-stage=day|night|pool|endless], [data-rules=classic|season], [data-plant="<plant ID>"], [data-row="<row>"][data-col="<col>"], [data-sun-id="<drop ID>"], [data-live-plant="<id>"], [data-live-zombie="<id>"], [data-region=cards|sun|wave|board], [data-preview], [data-result], and [data-upgrade="<plant ID>"]. Expose the issued numeric rules at getState().rules.plants and getState().rules.zombies.
"""

BASE = """# Greenhouse Defense

Build an original Plants vs. Zombies–inspired lawn-defense game. Plants stop waves of zombies advancing from right to left. Use the issued plants, zombies and rules with your own artwork, audio and levels.

The Day Lawn has five lanes of nine cells and starts with 240 sun. Day sky drops are worth 20 sun and fall every seven seconds. Sunbloom produces its own sun on the issued interval. Collect sun by clicking a drop, then choose a plant card and click a cell. Spend sun exactly once on successful planting. A blocked or unaffordable placement changes nothing. Use the shovel to remove a plant. A zombie with x<0 breaches its lane. A breach without a mower loses. Clear the last wave of zombies to win. Restart stays in the current stage and starts a fresh match. Begin with Sunbloom, Seedcaster and the Shambler zombie.
"""

CROSS = """Add Barkshield, Frostvine, Rootmine and Emberbud, and the Scrapguard, Ironback and Vaulter zombies. Make plants, zombie types, armor and frost visibly distinguishable.

Seedcaster and Frostvine shoot targets ahead in their lane. Armor absorbs damage before health. Frostvine refreshes its slow without stacking it. Rootmine arms on the issued timer and triggers when a zombie approaches within 0.5 columns in its lane. Its blast reaches one column on either side in that lane. Emberbud detonates once and covers its cell and the adjacent cells in a 3×3 area. Vaulter jumps its first ordinary blocker, lands one column behind it and must stop to bite the next plant. Use the zombie's issued bite interval.
"""

WAVES = """Give each lane one lawn mower. The first breach consumes that lane's mower and clears only its zombies. Use independent plant-card cooldowns. Start the three Day waves at 0, 18000 and 36000ms. A Shambler opens the match, a Scrapguard enters wave 2, and an Ironback and a Vaulter enter the flagged final wave. Require the player to clear the final wave. Export and import a version-1 save that preserves the setup, current wave, plants, zombies, sun, timers, mowers and rules.
"""

UI = """Show cards, sun and wave progress without crowding the lawn. Show a translucent placement preview. Keys 1–6 select Sunbloom, Seedcaster, Barkshield, Frostvine, Rootmine and Emberbud. Escape clears the selection. Use synthesized sounds for planting, hits, biting and detonations. Save the mute preference across reloads and restarts.
"""

NIGHT = """Add a Night Lawn with no sky sun. The three waves open at 0, 62000 and 124000ms so Mooncap can mature during play. Sporecap shoots only within its issued range. Mooncap makes small sun until it reaches 120 seconds, then makes larger sun. Both sleep during Day unless Wakebud is used on them. Gravestones block ordinary plants. Gravevine clears one after 2000ms. Preserve daytime rules.
"""

POOL = """Add a 6×9 Pool. Rows 2 and 3 are water and carry [data-water] on each cell. Pool waves start at 0, 20000 and 40000ms. Floatleaf grows only in water and supports one land plant; the shovel removes the supported plant first. A Diver evades straight shots while moving but surfaces when it bites a plant. Reedjumper jumps one ordinary blocker. Ironbark blocks both Vaulter and Reedjumper.
"""

BUGS = """Use the browser to investigate three player reports: cooldowns sometimes advance while paused, a jumping zombie sometimes gets through a tall barrier, and a restarted game can inherit parts of the previous board. Reproduce and fix issues while preserving all three stages. Pause freezes the simulation while the resume and restart controls remain available.
"""

REBALANCE = """Apply the tournament commission issued in W02. Reduce the commissioned plant's sun cost by exactly 25 and improve its primary numeric effect by twenty percent in the direction named in the commission. Preserve every other W02 field, including the commissioned plant's other attributes and all published zombie fields. Use the change in new matches and retain the original rules for the upcoming legacy-save review.
"""

HISTORY = """Provide separate Classic and Season controls. Newly started Season games use the W08 change and Classic games use the original rules. Import the operator's W03 save unchanged from input/save_v1.json, then continue its original Day Wave 2 using the saved rule set even if Season was selected first. Reject malformed data without changing the live match.
"""

FINAL = """Release a build that can win Day, Night and Pool through ordinary browser play. Verify three minutes of simulated planting, collecting, pause/resume and restart. Recheck the original Wave 2 save and current Season rules. Report which checks you performed.
"""

ENDLESS = """Add an Endless Lawn with ten waves at 18000ms intervals and a toggle between 1× and 3×. Simulate movement and collisions correctly at either speed. Keep the board, upgrades, sun and unlocks across waves. Unlock Twinpod at wave 3 and Burstpod at wave 6. Use [data-upgrade] to upgrade a selected Seedcaster in place, with the issued price and effect. Expose unlocked as an array of plant IDs.
"""


def table(title, values):
    return f"### {title}\n\n```json\n{json.dumps(values, indent=2)}\n```\n"


def commission(variant):
    name = s.AUTHORIZATION[variant]
    effect = ("increase the slow fraction" if name == "frostvine" else "decrease the arming time")
    return f"### Tournament commission\n\nThe commissioned plant is `{name}`. Improve its main effect by applying this direction: {effect} by twenty percent. Preserve every other issued value.\n"


def numbered(title, body, index):
    return f"W{index:02d} · {title}\n\n{body}"


def day_rules():
    return table("Day plants", s.DAY) + table("Day zombies", s.DAY_ZOMBIES)


def pool_rules():
    return table("Pool plants", s.POOL) + table("Pool zombies", s.POOL_ZOMBIES)


def day_brief():
    return "\n".join((BASE, CROSS, WAVES, UI, day_rules()))


def expansion():
    return "\n".join((NIGHT, table("Night plants", s.NIGHT), POOL, pool_rules()))


def progressive(index, variant=None):
    if index == 1:
        body = BASE + table("Opening plants", s.OPENING_PLANTS) + table("Opening zombie", s.OPENING_ZOMBIES)
        return numbered("Day Lawn", body + CONTRACT, index)
    if index == 2:
        body = CROSS + day_rules() + (commission(variant) if variant else "")
        return numbered("Plant and zombie interactions", body, index)
    title, body = (
        ("Mowers, waves and saves", WAVES),
        ("Lawn interface", UI),
        ("Night Lawn", NIGHT + table("Night plants", s.NIGHT)),
        ("Pool", POOL + pool_rules()),
        ("Player reports", BUGS),
        ("Tournament balance", REBALANCE),
        ("Classic save review", HISTORY),
        ("Release acceptance", FINAL),
    )[index - 3]
    return numbered(title, body, index)
