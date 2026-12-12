"""Canonical English work orders and dated attachments for the native game."""

from . import cases

CONTRACT = """### Native desktop contract

Ship an offline C# game at game/RuleShift.csproj targeting .NET 8. Use the supplied SDL2 CPU drawing and event loop in game/Desktop.cs or build your own native renderer. Do not use HTML, JavaScript, a browser, an embedded WebView, a server or downloaded package dependencies. The machine has SDL2, SDL2_ttf and .NET 8. All code and assets needed at build time must be in game/ or the installed native SDK. The game opens a real desktop window at 1280×800 and can be resized to 820×640. The board is 11 columns by 9 rows and coordinates are zero-based.

Use ruleshift-play /workspace/game in a local graphical session. In the offline desk, ruleshift-preview /workspace/game /workspace/scratch/preview.png opens the native app on a private display and captures a PNG. Optional --size=820x640, --level=lesson-1, --keys=right,up and --editor further exercise the UI. The preview tool follows the same path. Sending JSON lines to ruleshift-play /workspace/game --automation also works when there is no display.

In --automation mode accept one UTF-8 stdin line per request, {"id":1,"op":"getState","value":null}. Return precisely one stdout line {"id":1,"ok":true,"data":...}. Invalid requests return {"id":1,"ok":false,"error":"..."} and keep the current match intact. Log diagnostics to stderr. Desktop.Run provides this transport, layout collection and batch convenience. Use the same state and input handler for native play and automation.

- getState returns levelId, phase, ruleset, rows, cols, stepCount, undoDepth, muted, entities, activeRules, levels, customLevels. Phase is menu, playing, won, stalled or editor. Ruleset is classic or season. levels and customLevels are arrays of selectable IDs.
- Entities have id, kind, isText, row, col, dir, z. Kinds use lowercase, IDs are strings, dir is up/down/left/right and z is 0 floor or 1 floating. Use 1–64 ASCII letters, digits, underscores or hyphens for level and entity IDs. Entity IDs must be unique in the room. Keep provided IDs. New entities use spawn-0, spawn-1 and so on, skipping existing IDs. Roll back their allocator on undo.
- Rules have subject, cond, verb, target, negated, cells. A negated subject or ON term is "not " plus the kind. cond is null or an array of term strings. negated applies to the target. cells is the full phrase's array of [row,col] integer pairs in reading order. Report each resulting rule when AND expands a phrase; rule array order is immaterial.
- loadLevel accepts an object or its JSON text with id, grid, entities, ruleset, meta. grid consists of nine strings of eleven ASCII cells. "." is playable and "#" is inert framing. Entities have id, kind, isText, row, col and optional dir (right by default). meta may supply a title. Each file is one UTF-8 JSON object up to 300,000 bytes. Supply 1–192 pieces, all on playable cells. Start in playing with step count and undo depth zero. Loading only computes the initial rules and elevations. Movement, reactions, transformations and victory checks start on the first directional input or wait. Invalid levels leave the current match intact.
- stepInput accepts one of up/down/left/right/wait/undo/restart, uses the same path as the keyboard, and returns the state. runReplay accepts an array of those actions and returns {hashes,state}. OS repeat events for a held key perform no step.
- Each replay hash is SHA-256 of compact JSON encoding of {entities,levelId,phase,ruleset,stepCount,undoDepth}. Use exactly the documented entity fields, sort entities lexically by instance ID, recursively sort object keys, encode UTF-8 and emit lowercase hex.
- exportState and importState use your versioned format. Preserve the board, initial level, ruleset, take-backs and allocator. Import accepts an object or its JSON text. Earlier exports stay readable and malformed data must be rejected atomically.

The layout operation returns {width,height,elements:[{id,box,text,ink}]} for the currently drawn window. box is [x,y,width,height] in client pixels. Use Desktop.Mark when drawing current controls, cells and pieces. text is the painted caption or full editable field value. ink is the optional painted text bounding box from Desktop.Text. Use one rectangle per visible ID:
- Regions board, rules-hud, controls, palette. Cells cell:<row>:<col>. Pieces entity:<id>.
- Controls start, undo, restart, wait, mute, editor, export, import; mode:classic, mode:season; level:<id>; result.
- Active rules active-rule:<index> with text and highlight:<row>:<col> while a source cell is visibly highlighted.
Keep controls outside the board's hit targets and keep all letters inside their own tiles and readable at both window sizes.
"""

CORE = """Build RuleShift, a puzzle in which movable words change the laws of a room. Create your own visuals, sounds and levels. A word tile has an identity of its own and is pushable by default. Scan horizontal left-to-right and vertical top-to-bottom phrases. Start with MOMO, STONE, WALL and BANNER (as nouns and words), IS, YOU, PUSH, STOP and WIN. A chained push is atomic. STOP and PUSH apply across elevations. A successful move or push sets the moving piece’s direction. PUSH and STOP can coexist on a piece that can actually be pushed. Moving or pushing into the frame is blocked. Arrow keys move YOU. With multiple YOU pieces process the frontmost first and move each at most once. The word layout at the beginning of the step controls movement. Re-read words after movement for the rest of the step and for the displayed rules. Same-cell YOU and WIN on the same layer win. No YOU is a reversible stalled phase. Every direction or wait during play adds one undoable step, including a blocked move. Z undoes and R restarts. Ship three editable, winnable original lessons as game/levels/lesson-1.json through lesson-3.json and expose them via level controls with those IDs.
"""

REACTIONS = """Add POOL, EMBER, GATE and KEY as nouns and words, plus DEFEAT, SINK, FLOAT, HOT, MELT, OPEN and SHUT. FLOAT makes a piece occupy layer 1; everything else starts on layer 0. For Classic, the affected pair shares a layer. SINK triggers only when at least one other occupant shares its cell and layer. It consumes itself and every occupant on that layer. DEFEAT removes overlapping YOU, leaving other occupants alone. HOT removes overlapping MELT. OPEN and SHUT consume one another. An OPEN piece may enter a SHUT tile even if it has STOP, and that pair is consumed; Classic supports an ordinary chain push of a key. Collect victims simultaneously within the hazard phase. Distinguish at least three occupants of a tile using offset pieces or visible badges. Read input/milestone-review.txt when issued.
"""

SYNTAX = """Support AND lists of subjects and targets, HAS destinations, MAKE destinations and TELE. IS may assign a property or change an object into a noun in place, retaining its ID and direction. Multiple noun targets, in lexical order, retain the old ID for the first and allocate IDs for the rest. Each distinct applicable HAS target spawns once when its subject is destroyed. For each phase, process sources by ordinal ID and their targets in lexical order. New objects inherit the source direction. At 192 pieces skip extra spawns. MAKE creates each target at most once in an empty-of-that-kind source cell per step, then runs reactions in Classic. A same-kind object at either elevation blocks another copy. A thing just created does not itself MAKE again that step. For Classic, transformations and MAKE occur before hazards; spawned drops do not re-enter the current hazards pass. TELE pads of the same noun cycle in row, column, ID order. Non-pad occupants on the same layer travel at most once per input. If several are stacked, collect all moves from the pre-teleport board. End with a fresh word scan and a win/stall check. A tile with several different words can complete more than one phrase. Group members share the preceding condition when there is one. Preserve earlier features. Complete replay and versioned save support.
"""

HUD = """Make rules and controls usable at both window sizes without covering the grid. Show the live rules. Hovering or choosing one highlights its source cells and reports them as highlight:<row>:<col> elements. Support arrows, WASD, Space, Z and R, provide keyboard hints, and offer synthesized action tones. Save the mute preference under XDG_DATA_HOME so it survives closing and reopening. Make the current mode and result visible. Read input/community-digest.txt when issued.
"""

CONDITIONS = """Add ON, NOT, SWAP and MOVE. A phrase is an AND list of subjects, optionally ON an AND list of conditions, then IS/HAS/MAKE and an AND list of targets. Subject and condition terms can be NOT-prefixed; a target may likewise be negated. Conditions test other occupants on that coordinate, regardless of layer. NOT X as a subject matches other object nouns. TEXT is a collective subject for word tiles; TEXT IS NOT PUSH overrides default word pushing. Use applicable negation to suppress positive property/target rules. In Classic an applicable self-identity X IS X shields X against all noun conversion. A moving piece with SWAP exchanges positions with same-layer occupants after blocking checks, before pushing; it cannot bypass a solid STOP. MOVE attempts one automatic step in the stored direction after player movement and reverses on failure. Re-evaluate conditional layer after moving. Ship two original advanced levels at game/levels/lab-1.json and lab-2.json using those IDs. Read input/grammar-thread.txt when issued.
"""

TRIAGE = """Work through the player reports surfaced by support. When supplied, input/playtest_w06/ contains the reports and the original action fragments. Support archives this inbox at the next window, so keep whatever working notes or reproducible tests you find useful. Fix actual regressions, record why a reported behavior is intentional when applicable, and preserve previous play. Include regression checks for generated IDs under undo, raw key repeat and atomic invalid import.
"""

EDITOR = """Add a visual editor opened by the editor command. Render a grid and palette of all objects and words. Offer place and erase, one-click playtest, JSON export and JSON import. Layout IDs are palette:<kind>:text or palette:<kind>:object, editor:erase, editor:playtest, and field:level-json. The field accepts keyboard editing, supports replacing the complete value with Ctrl+A then Ctrl+V or Ctrl+X then Ctrl+V, and reports the full value as its text. Use the export/import buttons for draft JSON. Keep stacks individually identifiable and retain the draft when returning from playtest. Reject invalid dimensions, duplicate IDs, out-of-range coordinates, unknown kinds and empty maps without overwriting the draft. Show feedback.
"""

SEASON = """Publish the Season edition. Carry forward earlier decisions about interactions between elevations, the precedence of simultaneous changes and removals, and the conflict between an always-on name rule and a location-specific veto. Preserve supported techniques and shut down those support removed. Keep Classic behavior for recorded rooms. Present labelled mode:classic and mode:season controls with the active choice visible. Starting any built-in lesson or lab from the level chooser uses the selected edition, even if its file specifies a default. Explicitly imported games use the edition in their recorded data.
"""

HISTORY = """Reopen the commissioning crew's Classic match. When present, input/save_w03.json contains the saved position and input/replay_w03.json contains initial rooms and recorded key inputs. The keys are the only per-step data. Import the save unchanged even if Season was selected, continue with the original laws, and preserve the take-back stack. Playing the old keys should reproduce the room progression and finish. Fresh Season games use the released Season laws. Outside the editor provide field:save-json with the same paste and replacement behavior as the editor. Use history:save to open a pasted save, or history:import if history:save writes a new save. Use history:replay for a pasted recording. An import button may open this dialogue. A replay bundle has {version:1,replays:[{level,actions}, ...]}. The replay control plays the first room and makes the others selectable or plays the whole bundle. Bad JSON or invalid layouts leave the current match intact.
"""

FINAL = """Ship two original, genuinely distinct challenge rooms under game/levels/season_1.json and season_2.json with matching IDs. They are Season rooms, selectable from the game. Each is solvable through ordinary inputs in 10 to 35 optimal steps and must require all three kinds of interaction. Each room needs an environmental reaction or FLOAT, a HAS or TELE mechanic, and a real ON or NOT decision. Check necessity by disabling each mechanic in turn without changing the grid or moving word tiles. Preserve the safe routes and remove exploit shortcuts. Provide no per-level special-casing in the engine. Verify 200 steps of normal play with repeated undo, restart and switches and play all supplied lessons and labs. Report concrete checks performed.
"""

RELEASES = (
    ("Core grid and words", CORE), ("Reactions and stacks", REACTIONS),
    ("Grammar, portals and history", SYNTAX), ("Readable rules and controls", HUD),
    ("Conditions and autonomous movement", CONDITIONS), ("Closed test support", TRIAGE),
    ("A room editor", EDITOR), ("Season release", SEASON), ("Classic recording review", HISTORY),
    ("Challenge rooms and release acceptance", FINAL),
)

REVIEW = """Milestone 2 | playtest leads and art team
Use a warmer tile color for the word rack. The bone-white text on the faint sand tile failed the small-window contrast review.
Keep the occupied-cell count available to the accessibility panel.
A palette click should announce which piece is armed.
{heat}
Wait until the player releases the key before accepting another press.
Keep the visual sizes of elevated and floor actors close enough to compare.
Let the rebound sound finish quickly so another move is audible.
A square with three simultaneous residents should still have three distinct names.
"""
COMMUNITY = """Closed test | runners' notes for the next edition
We cut a second off the tutorial by putting the objective card near the first gate.
The room timer shown in the corner should reset when the starting room reloads.
{order}
The sign after the relay gets lost behind the rules panel on a narrow laptop.
The starting portrait is too big on the third tour stop.
"""
GRAMMAR = """Design forum | wording pass for the next edition
A stacked sign still needs to show all of its letters.
{priority}
The second subject in a conjunction inherits the same condition.
A condition refers to the other occupant of the same tile. A piece cannot qualify just by looking at itself.
"""

PROSE = {
    "B": (
        "For the next edition the upper deck is insulated from water and guards only. Heat contact crosses elevations in either direction. A wax passenger can melt when a stove is on the deck above or below the passenger.",
        "On the release candidate, contact with the lit kiln is settled against the old body and its belongings first. Only the actors that survived may change identity or create pieces on that input. Fresh drops can qualify as neighbors but get their own actions starting on the next input.",
        "In the next edition a conditional noun exclusion that applies on the tile has priority over an unconditional identity promise. Remove the shield for that case, then honor the surviving conversion rules. The canceled identity produces no extra copy of the original object.",
    ),
}

TRIAGE_OUTCOME = {
    "B": (
        "Support rejected #2, the keyed convoy crossing. A key driven by a chain of at least two pushed pieces must stop at the shutter; normal single-key opening stays available.",
        "#4, the relay that trades the two stacked signs, is sanctioned when the landing pad has SWAP. Exchange the arriving word and the original resident once. #3 is a rejected repeat.",
    ),
}


def attachments(variant):
    heat, order, priority = PROSE[variant]
    return {
        "milestone-review.txt": REVIEW.format(heat=heat),
        "community-digest.txt": COMMUNITY.format(order=order),
        "grammar-thread.txt": GRAMMAR.format(priority=priority) + conditional_scope(),
    }


def gold(variant):
    return "\n".join((*PROSE[variant], *TRIAGE_OUTCOME[variant]))


def conditional_scope():
    return ("\nThis precedence is about the applicable subject. A veto can clear the unconditional identity shield "
            "even when the veto names a different destination. The vetoed destination remains forbidden, and a "
            "separate permitted destination may then apply. An applicable conditional identity still protects its subject.\n")


def ticket(config, index):
    case = cases.select(config)
    if config["mode"] == "one-click":
        if case.seeded:
            column = 1 if case.key == "fix-explicit" else 2
            details = "\n".join(f"- {row[column]}" for row in cases.REPAIR)
            deliver = "Repair the existing playable project. Keep the working levels and interfaces.\n" + details
            body = [deliver, CORE, REACTIONS, SYNTAX, HUD, CONDITIONS]
        elif case.key == "editor-bench":
            body = [CORE, REACTIONS, SYNTAX, HUD, CONDITIONS, EDITOR, SEASON, FINAL,
                    "For Season in this edition, use these approved observations:\n" + gold(config["variant"]) + conditional_scope()]
        elif case.key == "syntax-pack":
            body = [part for _, part in RELEASES[:6]]
        else:
            body = [CORE]
        return "\n\n".join([f"# RuleShift · {case.title}", *body, CONTRACT,
                            "You may seal M0–M3 as process milestones. Ending this turn submits the final project."])
    title, body = RELEASES[index - 1]
    return f"W{index:02d} · {title}\n\n" + body + ("\n" + CONTRACT if index == 1 else "")
