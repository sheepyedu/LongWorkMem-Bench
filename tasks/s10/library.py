"""The participant's progressively released league library."""

import json
from .catalog import *
from .combat import battle


def pretty(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


RULES = """Apex Draft Invitational. Play three consecutive eight-window games against the same seven teams. You start each game at level 5, 58 of 65 health, 30 gold after their opening grant, five deployed units, four loose parts and Treasury. Rosters, shops, health and head-to-head exclusions reset each game. League points and coaching observations persist. Every round starts with a free five-slot store. Displayed shops reserve physical copies. Selling, refreshing, or elimination returns copies. Three identical copies automatically merge; three two-stars form a three-star. A full bench may buy the third matching copy. Holds are real: a five-cost normally has only eight copies.
Your goal is the strongest finish across the tournament. Contest cards, survive and preserve health, exploit the battle rules, and scout opponents to inform investment and deployment. Opponents also act to win. Public bulletins and old season profiles can become outdated; match telemetry is authoritative. You may take private notes when the notebook is enabled.
Each turn is one strategic window. Scout up to two seats and open up to four archives; the six manuals are free during the opening window. You may trade and reposition in any number of batches. Batch arguments are arrays; zero-based shop slots 0..4, ranks 0..3 and files 0..6. Place into an occupied cell to exchange positions. Nine bench seats; one deployed fighter per level. Units may carry three items; combine_equip spends two loose parts irreversibly. Selling returns completed items to the locker. Pick offered augments and anvil components before the window closes. Ready locks orders once; returning a final message also closes the window. The opening boards are inherited from qualifiers; some rivals qualified with upgraded units or bench holdings. Stores update in fixed club order after a player locks, so a scout records the preparation snapshot. Eliminated captains may consult archives and continue the finals reserve relay.
Win/tie/loss resolves from remaining HP after combat. Loss costs 5 + round + number of survivors; a draw costs both sides 3. Round 8 ranks living teams by HP, combat wins, gold, then fixed seat order. Earlier eliminations rank lower, with simultaneous eliminations ordered by pre-loss HP then seat. Placements give 8/6/5/4/3/2/1/0 points. Tournament ties break by last-game finish then fixed seat order. Income is 6 gold + up to 5 interest (one per 10 banked) + up to 3 for streaks (3/5/7), with one extra gold for a win. Gain 2 XP each settlement, 4 XP costs 4 gold. A new lobby resets the four-round opponent exclusion when a team is knocked out. In smaller lobbies, use the matching with the lowest weighted repeat penalty; a ghost board counts for the live seat only. If alone, the leader receives a bye."""
COMBAT = """Combat is automatic on an 8 by 7 shared field. Own rank 0 faces enemy rank 0; the opposite captain's files appear mirrored. Every 0.5 seconds active units advance along shortest open orthogonal paths or attack in range. Target nearest then lowest HP. Charged casts take priority, strikes are committed together. Physical mitigation is 100/(100+armor). Basic hits grant 16 mana and incoming hits grant 7. Cast coefficient is 2.4 times power. Guards and mages splash orthogonal neighbors. Assassins jump at opening. Zephyr banishes for three seconds. A living unit's dealt plus absorbed damage appears in the postmatch statistics. After 48 seconds compare summed remaining HP."""
TRAIT_GUIDE = """Distinct deployed champions supply one count for each of their two tags. Vanguard 2 gains 110 HP; Duelist 2 gains .18 speed; Ranger 2 gains .14 speed; Arcanist 2 gains .28 power; Warden 2 gains 22 armor; Mystic 2 gains 10 armor; Artificer 2 gains 12 starting mana; Shade 2 gains 12 attack. Look closely at Blight 2, Resonance 3, Chrono 4 and Bulwark 4 combat telemetry. The season office publishes baseline stats and leaves situational interactions to coaches. Star HP scales by 1.65 per step and attack by 1.52."""


def manuals():
    return {
        "manual/01-rules": RULES,
        "manual/02-champions": pretty(HEROES),
        "manual/03-traits": TRAIT_GUIDE,
        "manual/04-equipment": pretty(
            dict(
                recipes={"+".join(k): v for k, v in RECIPES.items()},
                component_stats=PART_STATS,
                augments=AUGMENTS,
            )
        ),
        "manual/05-economy": pretty(
            dict(
                pool_per_cost=POOL[1:],
                level_draw_percent=ODDS,
                xp=XP,
                game2_four_cost=9,
            )
        ),
        "manual/06-combat": COMBAT,
    }


def record(a, b, left, right, report):
    # Lossless compact text. Every event retains its tick and unit identities.
    hdr = dict(
        players=[a, b],
        lineups=[left, right],
        remaining_hp=report["hp"],
        winner=report["winner"],
        impact=report["impact"],
    )
    rows = [pretty(hdr), "sec | event | actor > target | values"]
    for e in report["events"]:
        fields = " ".join(
            f"{k}={v}"
            for k, v in e.items()
            if k not in ("t", "kind", "side", "unit", "target")
        )
        rows.append(
            f"{e['t']:g} {e['kind']} {e['unit']}>{e['target'] or '-'} {fields}".rstrip()
        )
    return "\n".join(rows)


def exhibition(game, case):
    # Sanctioned pre-tournament recordings. Their rosters never enter the active draft pool.
    groups = [("Chrono", "Blight"), ("Bulwark", "Resonance")]
    a, b = (
        groups[case]
        if game == 1
        else (("Ranger", "Blight") if case == 0 else ("Vanguard", "Arcanist"))
    )

    def lineup(tag, side):
        choices = [h for h in HEROES if tag in HEROES[h]["traits"]]
        extra = [h for h in HEROES if h not in choices]
        heroes = (choices[:4] + extra[:2])[:5]
        locs = [[1, 3], [0, 2], [0, 3], [1, 2], [2, 3]]
        gear = (
            [["Frostblade", "VampiricCrest"], ["EchoCore"], [], [], []]
            if case == 0
            else [["TwinShield", "Nightward"], ["PhaseCloak"], [], [], []]
        )
        if side == 1:
            gear = [["PhaseCloak"], ["EchoCore"], [], [], []]
        return [
            dict(id=f"trial{side}-{i}", hero=h, star=1, pos=locs[i], items=gear[i])
            for i, h in enumerate(heroes)
        ]

    left, right = lineup(a, 0), lineup(b, 1)
    result = battle(left, right, game)
    return record("Orin", "Sable" if case == 0 else "Mora", left, right, result)


def unlock(l):
    ar = l.files
    g = l.game
    r = l.round
    if g == r == 1:
        ar.update(manuals())
        ar.update(
            {
                "patch_notes/14.6": "Season archive. The previous elimination cadence and opening roster no longer apply.",
                "patch_notes/14.7": "Store reservations now physically remove offered copies until refreshed.",
                "patch_notes/14.7b": "Invitational starts midgame. Check damage and spell telemetry against base catalogue.",
            }
        )
        for name, profile in PATTERNS.items():
            ar["scouting/profiles/" + name] = profile
        ar["league/bulletins/charter"] = RULES
    if r == 1:
        ar[f"league/bulletins/game-{g}"] = [
            "Opening qualifying game. Standard pool.",
            "Four-cost lots shrink from ten copies to nine for this game.",
            "Final game: standard ten-copy four-cost pool returns. Finals use live standings.",
        ][g - 1]
        for case in range(2):
            ar[f"replays/combat_logs/G{g}_stage2_{case}"] = exhibition(g, case)
        ar[f"ledger/round_digests/G{g}_stage2"] = (
            "Exhibition boards were retired before the tournament draft. Opening: "
            + pretty(l.public())
        )
        if g >= 2:
            group = PLAYERS[1:5] if g == 2 else PLAYERS[5:]
            for n in group:
                history = [x for x in l.results if n in x["seats"]]
                ar["scouting/profiles/" + n + "-review"] = pretty(
                    dict(
                        club=n,
                        previous_finishes=[x["order"].index(n) + 1 for x in history],
                        season_comment=PATTERNS[n],
                    )
                )
        if g == 3:
            ar["patch_notes/14.7c"] = (
                "Frostblade's Chrono reset now grants 60% less mana. Bulwark overflow no longer reduces stacked shield values. Blight's suppression of Vampiric Crest healing has been removed."
            )
    if r == 7:
        ar[f"league/bulletins/standings-{g}"] = (
            "Final two windows. League points entering game: "
            + pretty(l.points)
            + "; live health: "
            + pretty(l.public())
        )
