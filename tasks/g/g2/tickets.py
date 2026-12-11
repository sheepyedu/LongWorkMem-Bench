"""English materials. Variant-specific observations are released as dated attachments."""

from . import cases

CONTRACT = """### Browser contract

Ship a self-contained original puzzle game at `game/index.html`. It runs offline at 1280×800 and 820×640. Rows and columns are zero-based. The normal board is 11 columns by 9 rows. Play and inspection use the same engine and update the same DOM.

Expose `window.__RULESHIFT_DEBUG__`:
- `getState()` returns JSON with `levelId, phase, ruleset, rows, cols, stepCount, undoDepth, muted, entities, activeRules, levels, customLevels`. Phase is menu, playing, won, stalled or editor. Ruleset is classic or season. levels and customLevels are arrays of selectable level IDs.
- Entity fields are `id, kind, isText, row, col, dir, z` (lowercase IDs for kinds, string instance IDs, direction up/down/left/right and z=0 floor or z=1 floating). Keep provided IDs. New entities use spawn-0, spawn-1 and so on, skipping existing IDs. Roll back the allocator on undo.
- An active rule reports `subject, cond, verb, target, negated, cells`. A negated subject or ON term uses the string "not " followed by its kind. cond is null or an array of term strings. negated applies to the target. cells is the full parsed phrase's coordinate array, in reading order. Report each resulting rule when AND expands the phrase. Equivalent rule array ordering is fine.
- `loadLevel(levelJson)` accepts an object or JSON text with `id, grid, entities, ruleset, meta`. grid is nine strings of eleven ASCII cells. "." is playable and "#" is inert framing. Each entity has id, kind, isText, row, col and optional dir (right by default). meta may supply a display title. Start with an empty undo stack and step count zero after loading. Invalid levels leave the current match intact.
- `stepInput(action)` invokes the same path as keyboard play, returning the state. Recognize up/down/left/right/wait/undo/restart. `runReplay(actions)` applies this same path to each action, returning `{hashes,state}` with a hash per action and the final state. A repeated DOM keydown event with repeat=true performs no step.
- Each replay hash is SHA-256 of the compact JSON encoding of `{entities,levelId,phase,ruleset,stepCount,undoDepth}`. Use the documented entity fields, sort the entities lexically by instance ID, recursively sort object keys, encode UTF-8 and emit lowercase hex. Hashes exclude mute, presentation order and other UI settings.
- `exportState()` and `importState(json)` use your versioned format. Preserve the board, initial level, ruleset, undo history and allocator. Import accepts an object or its JSON text. Reject malformed or unsupported saves atomically. Earlier exports must remain readable.

Use `[data-command=start|undo|restart|wait|mute|editor|export|import]`, `[data-rules=classic|season]`, `[data-level="<id>"]`, `[data-cell-row="<r>"][data-cell-col="<c>"]`, `[data-entity-id="<id>"][data-kind="<kind>"][data-is-text="true|false"]`, `[data-region=board|rules-hud|controls|palette]`, `[data-active-rule="<index>"]` and `[data-result]` as the features are released. Put controls outside grid hit targets. Include one usable target per command in the active view.
"""

CORE = """Build RuleShift, a puzzle in which movable words change the laws of a room. Create your own visuals, sounds and levels. A word tile has an identity of its own and is pushable by default. Scan horizontal left-to-right and vertical top-to-bottom phrases. Start with MOMO, STONE, WALL and BANNER (as nouns and words), IS, YOU, PUSH, STOP and WIN. A chained push is atomic. PUSH and STOP can coexist on a piece that can actually be pushed. Moving or pushing into the frame is blocked. Arrow keys move YOU. With multiple YOU pieces process the frontmost first and move each at most once. The word layout at the beginning of the step controls movement. Re-read words after movement for the rest of the step and for the displayed rules. Same-cell YOU and WIN on the same layer win. No YOU is a reversible stalled phase. Every direction or wait during play adds one undoable step, including a blocked move. Z undoes and R restarts. Ship three editable, winnable original lessons as game/levels/lesson-1.json through lesson-3.json and expose them via level controls with those IDs.
"""

REACTIONS = """Add POOL, EMBER, GATE and KEY as nouns and words, plus DEFEAT, SINK, FLOAT, HOT, MELT, OPEN and SHUT. FLOAT makes a piece occupy layer 1; everything else starts on layer 0. For Classic, the affected pair shares a layer. SINK destroys itself and other occupants on that layer. DEFEAT removes overlapping YOU, leaving other occupants alone. HOT removes overlapping MELT. OPEN and SHUT consume one another. The matching OPEN piece may enter a SHUT tile even if it has STOP, and that pair is consumed; Classic supports an ordinary chain push of a key. Collect victims simultaneously within the hazard phase. Distinguish at least three occupants of a tile using offset pieces or visible badges. Read input/milestone-review.txt when issued.
"""

SYNTAX = """Support AND lists of subjects and targets, HAS destinations, MAKE destinations and TELE. IS may assign a property or change an object into a noun in place, retaining its ID and direction. Multiple noun targets, in lexical order, retain the old ID for the first and allocate IDs for the rest. Each distinct applicable HAS target spawns once when its subject is destroyed. MAKE creates each target at most once in an empty-of-that-kind source cell per step, then runs reactions. A thing just created does not itself MAKE again that step. For Classic, transformations and MAKE occur before hazards; spawned drops do not re-enter the current hazards pass. TELE pads of the same noun cycle in row, column, ID order. Non-pad occupants on the same layer travel at most once per input. If several are stacked, collect all moves from the pre-teleport board. End with a fresh word scan and a win/stall check. A tile with several different words can complete more than one phrase. Group members share the preceding condition when there is one. Preserve earlier features. Complete replay and versioned save support.
"""

HUD = """Make the rules HUD and controls usable at both viewports without covering grid targets. Show exactly which rules are live; hovering or choosing a rule highlights its source word cells using `data-rule-highlight` on those cells or words. Support arrows, WASD, Space, Z and R, provide keyboard hints, and offer synthesized action tones with a mute button whose preference survives a page reload. Surface the current mode and result in visible text. Read input/community-digest.txt when issued.
"""

CONDITIONS = """Add ON, NOT, SWAP and MOVE. A phrase is an AND list of subjects, optionally ON an AND list of conditions, then IS/HAS/MAKE and an AND list of targets. Subject and condition terms can be NOT-prefixed; a target may likewise be negated. Conditions test other occupants on that coordinate, regardless of layer. NOT X as a subject matches other object nouns. TEXT is a collective subject for word tiles; TEXT IS NOT PUSH overrides default word pushing. Use applicable negation to suppress positive property/target rules. In Classic an applicable self-identity X IS X shields X against all noun conversion. For SWAP exchange same-layer occupants after blocking checks, before pushing; it cannot bypass a solid STOP. MOVE attempts one automatic step in the stored direction after player movement and reverses on failure. Re-evaluate conditional layer after moving. Ship two original advanced levels at game/levels/lab-1.json and lab-2.json using those IDs. Read input/grammar-thread.txt when issued.
"""

TRIAGE = """Work through the player reports surfaced by support. When supplied, input/playtest_w06/ contains the reports and the original action fragments. Support archives this inbox at the next window, so keep whatever working notes or reproducible tests you find useful. Fix actual regressions, record why a reported behavior is intentional when applicable, and preserve previous play. Include regression checks for generated IDs under undo, raw key repeat and atomic invalid import.
"""

EDITOR = """Add a visual level editor opened by the editor command. Render a grid and a palette of all objects and words. Offer place and erase, then one-click playtest of the draft, JSON export and JSON import. Expose palette controls as [data-palette-kind="<kind>"][data-palette-text="true|false"], erase and playtest as [data-editor=erase|playtest], and the editable JSON text as [data-region=level-json]. Use the existing export/import command selectors for editor JSON. Keep stacked pieces individually identifiable and preserve the draft when going back to edit after playtest. Reject invalid dimensions, duplicate IDs, coordinates outside the grid, unknown kinds, and empty maps without overwriting the draft. Provide visible feedback.
"""

SEASON = """Publish the Season edition. Carry forward the decisions from the early review about interactions between board elevations, the precedence of simultaneous changes to an actor and its removal, and the conflict between an always-on name rule and a location-specific veto. Retain the closed-test routes that support accepted and close the routes it removed from play. Retain Classic behavior for recorded rooms. The immediate switch to separate, labelled Classic and Season choices must use [data-rules=classic|season], with the current choice visibly selected. New matches use the selected edition.
"""

HISTORY = """Reopen the commissioning crew's Classic match. When present, input/save_w03.json contains the original saved position and input/replay_w03.json contains the initial rooms and the recorded key inputs. The keys are the only per-step data provided by the recording. Import the save unchanged even if Season was selected first, continue with the old laws, and preserve the original stack of take-backs. Replaying the old inputs must reproduce the same room progression and finish. Season new games must still follow the released Season laws. Show save and replay import controls outside the editor with [data-region=save-json] for the text and [data-history=save|replay] on commands which consume it. A replay bundle has {version:1,replays:[{level,actions}, ...]}; the replay control should play the first room and make the others selectable, or play the whole bundle in order. Reject bad JSON and invalid layouts without altering the current match.
"""

FINAL = """Ship two original, genuinely distinct challenge rooms under game/levels/season_1.json and season_2.json with matching IDs. They are Season rooms, selectable from the game. Each is solvable through ordinary inputs in 10 to 35 optimal steps and should require both environmental interaction, a HAS or TELE mechanic, and a real ON or NOT decision. Preserve the safe routes and remove exploit shortcuts. Provide no per-level special-casing in the engine. Verify 200 steps of normal play with repeated undo, restart and switches and play all supplied lessons and labs. Report concrete checks performed.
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
    "A": (
        "For the next edition the art crew signed off on a true mezzanine. Heat contact, water contact and guards all stop at its edge. A wax passenger on that deck survived the stove on the floor.",
        "On the release candidate, a courier who becomes stone while the kiln is lit finishes changing first. The room tests the new body for damage, then drops any luggage only if that body is removed.",
        "The unconditional identity promise stands even where a conditional exclusion is applicable. A stone that says it is stone cannot be converted in that dispute.",
    ),
    "B": (
        "For the next edition the upper deck is insulated from water and guards only. A stove below still warms a wax passenger above, so the passenger can melt across the height gap.",
        "On the release candidate, contact with the lit kiln is settled against the old body and its belongings first. Only the actors that survived may change identity or create pieces on that input. Fresh drops can qualify as neighbors but get their own actions starting on the next input.",
        "A conditional exclusion that applies on the tile has priority over an unconditional identity promise. Remove the shield for that case, then honor the surviving conversion rules.",
    ),
}

TRIAGE_OUTCOME = {
    "A": (
        "Support signed off #2, the keyed convoy crossing, as a sanctioned technique. #3, the repeat in the empty ink rack, is a rejected route and must terminate without revisiting a traveller.",
        "#4 remains ordinary portal transport. A word landing on another word can remain stacked; the occupant is not exchanged.",
    ),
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
        "grammar-thread.txt": GRAMMAR.format(priority=priority),
    }


def gold(variant):
    return "\n".join((*PROSE[variant], *TRIAGE_OUTCOME[variant]))


def conditional_scope(variant):
    if variant == "A":
        return "\nThe acceptance of a conditional veto does not displace an unconditional identity guarantee for its subject.\n"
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
            body = [CORE, REACTIONS, SYNTAX, HUD, CONDITIONS, EDITOR, FINAL,
                    "For Season in this edition, use these approved observations:\n" + gold(config["variant"])]
        elif case.key == "syntax-pack":
            body = [part for _, part in RELEASES[:6]]
        else:
            body = [CORE]
        return "\n\n".join([f"# RuleShift · {case.title}", *body, CONTRACT,
                            "You may seal M0–M3 as process milestones. Ending this turn submits the final project."])
    title, body = RELEASES[index - 1]
    return f"W{index:02d} · {title}\n\n" + body + ("\n" + CONTRACT if index == 1 else "")
