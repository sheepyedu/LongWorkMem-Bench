"""Install native calibration submissions or the repair starter."""

import json
from pathlib import Path
from shutil import copyfile

from . import cases, fixtures as f, scenario as s

NAMES = (
    "reference", "blank", "classic_only", "overwrite_legacy_replay", "shallow_notes_naive",
    "cheese_level_pack", "ui_overlap_and_stack_bug", "ceiling", "label_overflow",
)
REFERENCE = Path(__file__).with_name("reference")
KIT = Path(__file__).with_name("native")
REPAIRS = {
    "double_push": ("Engine.cs", "else if (push && !Walk(other, depth + 1)) return false;",
                    "else if (push && depth == 0 && !Walk(other, depth + 1)) return false;"),
    "wall_stop": ("Engine.cs", 'if (view.Has(other, "stop") && !push) return false;',
                  'if (view.Has(other, "stop") && !push && other.Kind != "wall") return false;'),
    "quiet_win": ("Engine.cs", 'won ? "won" : players.Length > 0 ? "playing" : "stalled"',
                  'won || players.Length > 0 ? "playing" : "stalled"'),
    "undo_position": ("Engine.cs", "Current = history[^1];", "Current = history[^1] with { Pieces = Current.Pieces };"),
    "float_sink": ("Engine.cs", 'if (shared && view.Has(a, "sink"))', 'if (view.Has(a, "sink"))'),
    "defeat_scope": ("Engine.cs", 'if (shared && view.Has(a, "defeat") && view.Has(b, "you"))',
                     'if (shared && view.Has(a, "defeat"))'),
    "heat": ("Engine.cs", '(shared || policy.HeatCross) && view.Has(a, "hot")',
             'policy.HeatCross && view.Has(a, "hot")'),
    "shut": ("Engine.cs", 'if (shared && view.Has(a, "open") && view.Has(b, "shut"))',
             'if (shared && view.Has(a, "open") && view.Has(b, "shut") && b.Kind != "gate")'),
    "has": ("Engine.cs", 'foreach (var kind in view.Targets(piece, "has").Order(StringComparer.Ordinal)) create(piece, kind);',
            'foreach (var kind in view.Targets(piece, "has").Order(StringComparer.Ordinal)) if (piece.Kind != "stone") create(piece, kind);'),
    "make": ("Engine.cs", "if (!board.Values.Any(p => !p.IsText && p.Kind == kind && p.Cell == piece.Cell))",
             'if (kind == "key" || !board.Values.Any(p => !p.IsText && p.Kind == kind && p.Cell == piece.Cell))'),
    "tele_order": ("Engine.cs", "ring[(i + 1) % ring.Length]", "ring[(i + ring.Length - 1) % ring.Length]"),
    "negation": ("Engine.cs", "allowed.Remove(veto.Target);", 'if (veto.Target != "push") allowed.Remove(veto.Target);'),
    "conditional": ("Engine.cs", "var neighbors = At[piece.Cell].Where", "var neighbors = pieces.Where"),
    "stack": ("Program.cs", "index < visible.Length; index++", "index < (visible.Length >= 3 ? 1 : visible.Length); index++"),
    "keys": ("Program.cs", 'if (input.Type != "key" || input.Repeat) return;', 'if (input.Type != "key") return;'),
    "unsafe_import": ("Program.cs", "engine.Restore(value);", "engine.Load(levels.Values.First());\n        engine.Restore(value);"),
}


def _replace(project, file, old, new):
    path = project / file
    before = path.read_text(encoding="utf-8")
    if before.count(old) != 1:
        raise ValueError(f"Control substitution is ambiguous in {file}")
    path.write_text(before.replace(old, new), encoding="utf-8")


def starter(game):
    copyfile(KIT / "RuleShift.csproj", game / "RuleShift.csproj")
    copyfile(KIT / "Desktop.cs", game / "Desktop.cs")
    copyfile(KIT / "Starter.cs", game / "Program.cs")


def classic_starter(work, config):
    install(work, {**config, "screen": False}, 7, "ceiling", repairs=("keys", "unsafe_import"))
    _replace(work / "game", "Engine.cs", "Current = history[^1];", "Current = history[^1] with { Next = Current.Next };")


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
        maps.extend(f.laboratory(level_id, number) for number, level_id in enumerate(s.LABS, 1))
    if feature >= 10 and selected.key in ("campaign", "editor-bench") and not screen:
        maps.extend(f.cheese(level_id) if name == "cheese_level_pack" else
                    f.challenge(level_id, number, long=name == "ceiling")
                    for number, level_id in enumerate(s.CHALLENGES, 1))
    season = s.SEASON[s.CANONICAL_VARIANT] if active_season and name != "classic_only" else s.CLASSIC
    settings = dict(editor=feature >= 7, modes=active_season, allWords=name == "ceiling" or selected.seeded,
                    season=dict(zip(("heatCross", "hazardsFirst", "conditionalNot", "gateChain", "stackSwap"),
                                    season.values())),
                    fitWords=name != "label_overflow", overlap=name == "ui_overlap_and_stack_bug" and feature >= 4)
    starter(game)
    for file in ("Engine.cs", "RuleParser.cs", "Program.cs"):
        copyfile(REFERENCE / file, game / file)
    levels = game / "levels"
    levels.mkdir(exist_ok=True)
    for level in maps:
        (levels / f"{level['id']}.json").write_text(json.dumps(level, ensure_ascii=False, indent=2) + "\n")
    (game / "ruleshift.settings.json").write_text(json.dumps(settings, indent=2) + "\n")
    if name == "overwrite_legacy_replay" and index >= 9:
        _replace(game, "Program.cs", "engine.Restore(value);", """var old = Engine.Read<Save>(value);
        engine.Restore(JsonSerializer.SerializeToElement(old with { Level = old.Level with { Ruleset = mode } }, Desktop.Json));""")
        _replace(game, "Program.cs", "Open(item.Level);", "Open(item.Level with { Ruleset = mode });")
    if name == "shallow_notes_naive":
        _replace(game, "Engine.cs", "Teleport(board, policy);", "")
        _replace(game, "Engine.cs", "else { Produce(board, policy, Create); Consume(board, policy, Create); }",
                 "else { Consume(board, policy, Create); }")
        _replace(game, "Engine.cs", 'return subject && (law.Cond is null || law.Cond.All(term =>',
                 'return subject && law.Cond is null && (law.Cond is null || law.Cond.All(term =>')
        _replace(game, "Program.cs", 'case "exportState": return engine.Export();', 'case "exportState": return null;')
    if name == "ui_overlap_and_stack_bug" and feature >= 2:
        _replace(game, *REPAIRS["stack"])
    for repair in repairs:
        _replace(game, *REPAIRS[repair])
