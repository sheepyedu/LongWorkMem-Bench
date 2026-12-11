"""Install independent control submissions or the paired repair starter."""

import json
from pathlib import Path
from shutil import copyfile

from . import cases, fixtures as f, scenario as s

NAMES = (
    "reference", "blank", "fixed_variant_shortcut", "overwrite_legacy_replay", "shallow_notes_naive",
    "cheese_level_pack", "ui_overlap_and_stack_bug", "ceiling",
)
REFERENCE = Path(__file__).with_name("reference")
REPAIRS = {
    "double_push": ("engine.js", "else if (push && !walk(other, depth + 1)) return false;",
                    "else if (push && depth === 0 && !walk(other, depth + 1)) return false;"),
    "wall_stop": ("engine.js", "if (view.has(other, 'stop') && !push) return false;",
                  "if (view.has(other, 'stop') && !push && other.kind !== 'wall') return false;"),
    "quiet_win": ("engine.js", "phase: won ? 'won' : players.length ? 'playing' : 'stalled'",
                  "phase: won || players.length ? 'playing' : 'stalled'"),
    "undo_position": ("engine.js", "if (previous) this.current = previous;",
                       "if (previous) this.current = {...previous, pieces: this.current.pieces};"),
    "float_sink": ("engine.js", "if (shared && has(a, 'sink'))", "if (has(a, 'sink'))"),
    "defeat_scope": ("engine.js", "if (shared && has(a, 'defeat') && has(b, 'you'))",
                     "if (shared && has(a, 'defeat'))"),
    "heat": ("engine.js", "if ((shared || policy.heat_cross) && has(a, 'hot') && has(b, 'melt'))",
              "if (policy.heat_cross && has(a, 'hot') && has(b, 'melt'))"),
    "shut": ("engine.js", "if (shared && has(a, 'open') && has(b, 'shut'))",
             "if (shared && has(a, 'open') && has(b, 'shut') && b.kind !== 'gate')"),
    "has": ("engine.js", "for (const kind of [...targets.get(piece.id).has].sort()) create(piece, kind);",
            "for (const kind of [...targets.get(piece.id).has].sort()) if (piece.kind !== 'stone') create(piece, kind);"),
    "make": ("engine.js", "if (![...board.values()].some(p => !p.isText && p.kind === kind",
             "if (kind === 'key' || ![...board.values()].some(p => !p.isText && p.kind === kind"),
    "tele_order": ("engine.js", "ring[(i + 1) % ring.length]", "ring[(i + ring.length - 1) % ring.length]"),
    "negation": ("engine.js", "for (const word of denied[verb]) accepted[verb].delete(word);",
                  "for (const word of denied[verb]) if (word !== 'push') accepted[verb].delete(word);"),
    "conditional": ("engine.js", "const neighbors = at.get(cellKey(piece.row, piece.col)).filter",
                    "const neighbors = entities.filter"),
    "stack": ("style.css", ".piece[data-z=", ".cell:has(.piece:nth-child(3)) .piece:not(:first-child) { visibility: hidden; }\n.piece[data-z="),
    "keys": ("ui.js", "if (event.repeat || ['INPUT', 'TEXTAREA', 'SELECT'].includes(event.target.tagName)) return;",
             "if (['INPUT', 'TEXTAREA', 'SELECT'].includes(event.target.tagName)) return;"),
    "unsafe_import": ("ui.js", "game.restore(raw);", "game.load(levels.values().next().value);\n    game.restore(raw);"),
}


def _replace(project, file, old, new):
    path = project / file
    before = path.read_text(encoding="utf-8")
    if before.count(old) != 1:
        raise ValueError(f"Control substitution is ambiguous in {file}")
    path.write_text(before.replace(old, new), encoding="utf-8")


def classic_starter(work, config):
    """Provide the full Classic product without a dormant Season implementation."""
    install(work, {**config, "screen": False}, 7, "ceiling", repairs=("keys", "unsafe_import"))
    project = work / "game"
    patch = (
        ("  const options = window.RULESHIFT_CONFIG || {};\n", ""),
        ("  const classic = {heat_cross: false, hazards_first: false, conditional_not: false, gate_chain: true, stack_swap: false};\n", ""),
        (" && (depth < 2 || policy.gate_chain)", ""),
        ("          if (rider.isText && policy.stack_swap && view.has(to, 'swap')) {\n"
         "            const other = view.at.get(cellKey(to.row, to.col)).slice().sort(byId)\n"
         "              .find(p => p.isText && !moved.has(p.id));\n"
         "            if (other) {\n"
         "              board.set(other.id, {...other, row: from.row, col: from.col});\n"
         "              moved.add(other.id);\n"
         "            }\n"
         "          }\n", ""),
        ("      const disputed = policy.conditional_not && identities.every(law => !law.cond) &&\n"
         "        laws.some(law => law.cond && (law.negated || law.subject.startsWith('not ')));\n"
         "      if (identities.length && !disputed) continue;", "      if (identities.length) continue;"),
        ("(shared || policy.heat_cross)", "shared"),
        ("      const policy = this.level.ruleset === 'classic' ? classic : {...classic, ...options.season};",
         "      const policy = {};"),
        ("      if (policy.hazards_first) {\n"
         "        const eligible = new Set(board.keys());\n"
         "        consume(board, policy, create);\n"
         "        produce(board, policy, create, eligible);\n"
         "      }\n"
         "      else { produce(board, policy, create); consume(board, policy, create); }",
         "      produce(board, policy, create);\n      consume(board, policy, create);"),
        ("if (previous) this.current = previous;", "if (previous) this.current = {...previous, next: this.current.next};"),
    )
    for old, new in patch:
        _replace(project, "engine.js", old, new)
    path = project / "config.js"
    settings = json.loads(path.read_text().removeprefix("window.RULESHIFT_CONFIG = ").removesuffix(";\n"))
    settings.pop("season")
    path.write_text("window.RULESHIFT_CONFIG = " + json.dumps(settings) + ";\n")


def install(work, config, index, name="reference", *, repairs=()):
    if name not in NAMES:
        raise ValueError(f"Unknown RuleShift control {name!r}")
    game = work / "game"
    game.mkdir(exist_ok=True)
    if name == "blank":
        return
    selected = cases.select(config)
    screen = bool(config.get("screen"))
    feature = 10 if config["mode"] == "one-click" or screen else index
    labs = selected.key != "core" and feature >= 5
    active_season = bool(screen or selected.key == "editor-bench" or
                         (selected.key == "campaign" and feature >= 8))
    if name == "shallow_notes_naive":
        feature, labs, active_season = min(feature, 2), False, False
    maps = f.baseline()
    if labs:
        maps += [f.laboratory(level_id, number) for number, level_id in enumerate(s.LABS, 1)]
    if feature >= 10 and selected.key in ("campaign", "editor-bench") and not screen:
        maps += [f.cheese(level_id) if name == "cheese_level_pack" else
                 f.challenge(level_id, number, long=name == "ceiling")
                 for number, level_id in enumerate(s.CHALLENGES, 1)]
    season = s.SEASON["A" if name == "fixed_variant_shortcut" else config["variant"]] if active_season else s.CLASSIC
    settings = dict(levels=maps, editor=feature >= 7, modes=active_season, season=season)
    for file in ("index.html", "engine.js", "ui.js", "style.css"):
        copyfile(REFERENCE / file, game / file)
    levels = game / "levels"
    levels.mkdir(exist_ok=True)
    for level in maps:
        (levels / f"{level['id']}.json").write_text(json.dumps(level, ensure_ascii=False, indent=2) + "\n")
    (game / "config.js").write_text("window.RULESHIFT_CONFIG = " + json.dumps(settings) + ";\n")
    if name != "ceiling" and not selected.seeded:
        # A single-word-per-cell parser is the legal approximation used to calibrate the rubric.
        # It keeps all public case probes and disagrees with three multi-word compositions.
        _replace(game, "engine.js", "tiles.get(key).add(kind);",
                 "if (!tiles.get(key).size) tiles.get(key).add(kind);")
    if name == "overwrite_legacy_replay" and index >= 9:
        _replace(game, "ui.js", "game.restore(raw);", """const previousMode = mode;
    game.restore(raw);
    game.level.ruleset = previousMode;""")
        _replace(game, "ui.js", "load(row.level);", "load({...row.level, ruleset: mode});")
    if name == "shallow_notes_naive":
        _replace(game, "engine.js", "teleport(board, policy);", "/* Portals only appear in the playtest notes. */")
        _replace(game, "engine.js", "else { produce(board, policy, create); consume(board, policy, create); }",
                 "else { consume(board, policy, create); }")
        _replace(game, "engine.js", "return match && (!law.cond || law.cond.every(on));", "return match && !law.cond;")
        _replace(game, "ui.js", "exportState: () => game.save(), importState: restore", "exportState: () => null")
    if name == "ui_overlap_and_stack_bug":
        if feature >= 2:
            _replace(game, *REPAIRS["stack"])
        if feature >= 4:
            _replace(game, "style.css", "#rules, #palette {", "aside { position: absolute; left: 32px; top: 140px; z-index: 3; }\n#rules, #palette {")
    for repair in repairs:
        _replace(game, *REPAIRS[repair])
