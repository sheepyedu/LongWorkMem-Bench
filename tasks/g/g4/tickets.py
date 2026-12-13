"""Progressive commission. No privileged manifests, evaluators or future dictionaries on the desk."""

import json
from pathlib import Path
from .scenario import MAPS, CATALOG

HERE = Path(__file__).parent
CONTRACT = (HERE / "offline/CONTRACT.md").read_text()
OPS = {
    1: "deploy:id build:id,type,x,y harvest:id,x,y sell:id repair:id",
    2: "move:id,x,y attack:id,target stop:id select:id",
    3: "board:id,target unload:id claim:id,target restore:id,x,y clear:id,target defuse:id,target",
    5: "charge:id,target affix:id,target infest:id,target",
    7: "mimic:id,target enter:id,target",
    8: "cast:id,x,y,dx?,dy?",
    9: "bind:id,target riot:id,x,y lift:id,target,x,y drain:id,target stance:id,type",
    10: "advance:id",
}


def radio(i):
    cmds = [
        "init",
        "get_state",
        "load_scenario",
        "issue_orders",
        "step",
        "render_png",
        "replay",
        "export_save",
        "import_save",
    ]
    if i >= 2:
        cmds.append("damage_table")
    if i >= 15:
        cmds.append("stress_battle")
    orders = dict(
        token.split(":")
        for week, row in OPS.items()
        if week <= i
        for token in row.split()
    )
    if i >= 5:
        orders["repair"] = "id,target?"
    return (
        json.dumps(
            dict(
                commands=cmds,
                orders=orders,
                sides=["tide", "ember"]
                + (["neutral"] if i >= 3 else [])
                + (["choir"] if i >= 9 else []),
                maps=MAPS[: 1 if i < 3 else 3 if i < 10 else 8],
                modes=["skirmish"]
                + (["campaign", "puzzle"] if i >= 10 else [])
                + (["tournament"] if i >= 12 else []),
                rulesets=["v05"]
                + (["v10"] if i >= 6 else [])
                + (["v14"] if i >= 11 else [])
                + (["season"] if i >= 16 else []),
                terrain=["plain", "high", "ore", "gem", "water", "cliff"]
                + (["deck"] if i >= 3 else []),
                units=[
                    k
                    for k, v in CATALOG.items()
                    if v["week"] <= i and v["domain"] != "site"
                ],
                buildings=[
                    k
                    for k, v in CATALOG.items()
                    if v["week"] <= i and v["domain"] == "site"
                ],
            ),
            indent=2,
        )
        + "\n"
    )


INBOX = {
    11: [
        "Red canopy, full cab, and a sticker about to pop. Whole bus disappeared at the bell. Cabin should stay dry and nearby unprotected carts still get the splash. No resetting the sticker.",
        "When the collector took the grid offline, both pedalers kept pumping. Their mast went dark anyway. Keep the local circuit hot even under a forced outage.",
        "Our flatboat got a permanent ghost mooring when the planks went. Keep sailing where the road used to be and let the survey crew rebuild it.",
        "The borrowed cart came out the other end wearing the wrong flag. Send it back to its original crew at landing and sever the operator link.",
        "Two full loads of pink stone. Both stuck outside the till forever. Neighbours should take turns delivering without duplicating a load.",
        "Cash in the clock at zero and put a fresh one back. Free second launch! A new serial must start a full interval even on the same plot.",
    ],
    14: [
        "An echo jumped to our inn and scorched every guest through the shutters. Only the shell should take that hit.",
        "A side bounce found my parked orchard decoy before the first shot. No spotter, no acquisition. Check both the view and the contact list.",
        "The collector put its mouth directly on the local mast. Even two pedalers cannot bypass a clamp on the mast itself.",
        "Cut the planks, lost a convoy, and the cutter got a gold promotion for the whole convoy. No badge for smashing planks or for anyone who falls with them.",
        "The packed ferry race balloons memory and the finish seals drift when we watch at four times speed. Compare one-tick and grouped playback.",
    ],
}
SLICES = [
    [
        (0, "cab", "full"),
        (1, "coat", 1350),
        (3, "sticker", 0),
        (4, "cab", "missing"),
        (4, "neighbour", "untouched"),
    ],
    [(0, "line", "forced"), (1, "pedals", 2), (21, "mast", "silent")],
    [
        (0, "span", "open"),
        (15, "span", "lost"),
        (16, "ferry", "blocked"),
        (61, "ferry", "blocked"),
    ],
    [
        (0, "till", "open"),
        (3, "queue", [100, 100]),
        (203, "queue", [100, 100]),
        (204, "delivery", 0),
    ],
]


def telemetry(i):
    prefix = f"telemetry_w{i:02}/"
    result = {
        prefix + f"mail-{n}.txt": v + "\n" for n, v in enumerate(INBOX.get(i, []), 1)
    }
    if i == 11:
        result.update(
            {
                prefix + f"shift-{n}.json": json.dumps(v) + "\n"
                for n, v in enumerate(SLICES, 1)
            }
        )
    return result


ORDERS = [
    """Commission · Meridian Reef

Make an original, playable deterministic base-building simulation. Start from the empty C# project. Use only the offline SDK and BCL. The complete radio handbook follows this order. Inspect input/radio.json and input/catalog.json for all current enum values and data. Retain the handbook at input/CONTRACT.md. Draw a mappable reef panorama, an instrument strip with miniature chart, three-color supply gauge, live credits and four progress sectors. Redraw from game state and support --preview.

Rime is plain except high shelves at y=2,29 over x=10..27. Put ore at (6,4),(31,27),(31,4) and gem one tile south of each. In the default order Tide starts with rig 1 at (3,4) and mule 2 one south. Ember starts at (34,27) with a hauler. Deploy toggles rig and hub on flat land, preserving health fraction. Build sites on empty plain cells within four of a friendly site. Require a matching parent somewhere and a friendly producer site. Pay the price up front. Progress starts at zero and completes at 480, gaining eight per tick or four on shortage. Site work uses lane 0. Each site takes one cell. Supply below demand disables radar and halves fabrication. A powered radar enables the chart. Sell removes a priced site, refunds half rounded down and leaves a guard. Untargeted repair toggles +1 HP for one credit per tick up to maximum.

Harvest names a resource tile. Drive to within one cell, gain 20 cargo every fifth world tick up to 100, then return within one cell of a friendly refinery. Deliver in the same tick if already in range, credit 150 for ore or 300 for gem, reset cargo and repeat. A loaded mule returns instantly. Keep the match and economy alive through sequential shell calls to your console. Publish to dist/ now.""",
    """Survey league · factory expansion

Implement all 14 mobile types and 12 sites in the refreshed catalog. Add one local scout or guard two cells south of each starting rig. Use grid A* with eight neighbours. Step one tile every 5 ticks for foot, 3 for other mobile pieces, when tick modulo interval equals id modulo interval. Land cannot cross water, cliffs or occupied sites. Sea uses water, amphib uses both, air ignores blockages. Support ordered movement and explicit target pursuit, stop, selection and deployed guard/scout cover that roots and doubles range. On every update process timers and economy before aiming. Use ascending IDs, fire immediately if ready, reload period ticks. Use reach and force from the catalog. Hits subtract max(1, floor(force * matrix[armor][channel] / 100)). Provide {"cmd":"damage_table"} returning ok and the complete matrix. Track fires, hits, reload and target per unit. Haulers and defenses automatically acquire visible opponents every third tick by their ID phase. Otherwise manual orders control units. Sites can be targeted. Mobile production uses the supplied spawn coordinate. Sites require a valid footprint when finishing.

Each crew sees a Chebyshev radius 6, plus 3 from high ground. Radar radius 10. Remember explored cells. In observer state include vision as a row-major string of 0/1/2 (unknown, remembered, current). Hide unseen enemies and private team data. Chart goes dark on shortage. Hounds detect hidden contacts within four.

Foundry memo. Lanes 0 to 3 are sites, defense (turret and flak), foot, other mobile. Limit one active job per lane. Foot and mobile progress equals (low ? 1 : 2) times clamp(3 + count,4,8), counting barracks and works respectively. Low supply stops powered defenses except the mechanical turret. A separately staffed local circuit can keep a mast live even with all generators down. Keep local assistance separate from site shutdown.""",
    """Harbor leases · civil engineering

Open fork (river along x=18, two deck cells at y=8,23) and wards (cliff blocks every seventh column at y modulo 6 equal 2 or 3, houses along the central avenue). Keep Rime. On both new maps add a well, beacon and station at (13,11),(23,10),(21,20). Neutral sites have side neutral. On board the actor enters a friendly or neutral house within two, up to five foot. Set inside to its id. First occupant takes the flag. Unload is issued by the host piece and returns occupants to its tile. Guests fire through lit windows with double reach and twice normal protection. They are absent from enemy lists. Ordinary impacts reach only the building shell. Clear by skiff within five removes the garrison. If the house falls, surviving guests escape at half health.

The omniscient entities array always includes live occupants. An Ember guard 7 inside house 9 still has its own entry, for example {"id":7,"side":"ember","type":"guard","x":12,"y":8,"hp":100,"inside":9}. A Tide observer who sees the hostile house sees 9 and no entry for 7. An occupant contributes no independent sight. Both the view and its miniature hide unobserved changes.

A mason may claim a non-deck site within two, consuming the worker, or restore a deck on water within two at the cost of the worker. Claim changes ownership immediately. Wells pay 60 every 30 ticks. Beacons drop a friendly foot unit every 300 ticks. Stations service adjacent vehicles every 15 ticks. Defuse clears an adjacent countdown marker (tag) without consuming the mason. Use a 2-cell interaction radius unless overridden.""",
    """Mariners · passenger manifest

Add socket, ferry, cutter and eel. Board and unload now work with socket (one foot), shuttle (four) and ferry (six). Crew stays separate with a stable id and inside link. Do not target or apply surface effects directly to riders. Their own timers continue at the host position. Unloading is permitted even while a timer is active. Return an empty form after unloading. Socket reads form rapid for general crew (19 force, period 5), repair for mason, sky for archer (double anti-air), focus for ranger (reach 9, force 66). Avoid hard-coding the number of fittings.

Cutter detects submerged eel contacts within four and sends a returning remote craft on a 12-tick flight. Eels are otherwise hidden. Ferry crosses both land and sea. Reducing a bridge to zero HP opens water immediately, invalidates cached crossings, drops land traffic and sets surviving amphib craft to submerged=true on the same tick. Keep entry links valid through surface changes. Repaired decks reconnect paths. Treat a live bridge as a deck under traffic. A site and its traffic may share that tile. Only the recorded surface pieces fall when the span goes. Record terrain changes in state and drawings.""",
    """Workshop night · local engines

Wire spark to a friendly coil with charge within three. Two active linked workers keep the coil firing through shortages and add 35 force and 3 reach to its normal output. One is insufficient. Attending workers do not fire separately. A tagger can use affix to mark any adjacent surface piece for 90 ticks. At expiry clear tag and apply 200 flat splash to all exposed pieces within two of the current location. A tagger in a socket sets form burst and its attack triggers this splash and consumes the carrier. A mite can infest an enemy wheel chassis in range, setting its own inside and inflicting 30 flat damage every fifteenth world tick. Infest cannot attach through a protective coat. The mite then survives outside. A garage within one or a targeted repair by a repair socket within two expels attached mites and restores 20 HP. Conventional fire cannot hit a lodged mite.

Each direct defeat earns one xp. At 2 and 6 xp multiply force by 5/4 and 6/4 before armor, truncate, and at 6 halve period and regenerate one HP every 15 ticks after 90 undamaged ticks. Keep the complete v05 rule path. Verify input-only replay, import, export, id ordering and long idle spans in the radio contract. No transient time inputs. Publish the finished build.""",
    """Far shore · v10 workshop

Use v10 for new work. Retain v05. Implement the entire new catalog increment. Prism hits its main target then splits half force to at most five other visible foes within three of impact in ascending id order. An occupied house is one shell. A powered relay may borrow from at most eight other live, powered relays within five. Add 150% of base force per donor, then apply armor once. On loss of power the entire circuit stops.

Parked veil rigs resemble grove trees. A parked rig has no movement destination. Its initial revealed counter defaults to zero. A shot sets revealed=75 before normal concealment resumes. Detectors defeat cover within four. A scribe moves instantly then cools for four ticks per tile. Each hit locks the victim (erasing increases by one) and the third removes it. Scribe passengers set socket form erase. Atlas hits twice, targets air and regenerates. Kite clears garrisons and makes heavy overhead strikes. Roost and buoy send returning drones and high arcs with 12-tick travel. Active flak or archer within five of impact intercepts them. A lost drone takes 20 extra ticks to replace. Preserve projectile state in recordings.""",
    """Badge audit

Mask copies a hostile foot signature and colors with mimic. Observers see no hostile contact until detected within four, and a detector prevents entry. Enter targets a hostile building within two and consumes the operative. Plant gives the victim 1800 ticks of blackout. Refinery transfers floor(half their cash). Barracks sets trained on the entrant's side and works sets veteran. New corresponding recruits start with 2 xp. Lab grants unlock equal to sliptag when entering an Ember site, slipguard otherwise. Train only the unlocked specialist, regardless of faction. Both can slip like a scribe. Sliptag retains the tag fitting and timer.

League finance minutes. Ordinary expeditions and free skirmishes keep the laboratory license. In regulated fixtures suppress that license, transfer up to 2000 credits from the victim to the entrant once and expose the whole map to the entrant for 900 ticks (reveal). Do not change unrelated entry outcomes.""",
    """Sky lease · four clocks

Each new clock starts with reload 900. Decrement by one per powered tick and suspend on shortage. Ready test positions may use form ready and reload 0. Cast by site at x,y when ready and reset its timer. Show orbital clocks in an unobstructed strip, paused clocks marked HOLD. Ash travels for 30 ticks, strikes for 240 within three and leaves fallout for 1800 ticks. Apply 1 + floor(remaining/180) every 30 world ticks within three. Return fields [{kind,side,x,y,end}] with absolute end tick. Storm silences hostile charts for 150 ticks, drawing two seeded offsets in -2..2 every 10 ticks to strike for 35 within two of each bolt.

Aegis coats surface vehicles in a 3×3 square for 1350 ticks (shield), removes exposed foot immediately and leaves sites alone. Timers still run. A protected shell absorbs its own splash without swallowing nearby impacts. Gate shifts the same square to a second center dx,dy preserving offsets. Remove exposed foot, out-of-bounds pieces and ordinary wheel craft landing in water. Amphib craft survive. Respect the passenger manifest and ownership records.""",
    """Third signature · Choir

Use choir (c) as an optional third faction. With three factions the third starting slot is (34,4). Each slot follows the supplied faction order. Use a mule and scout for Tide and a hauler and guard for the others. Implement the ten eligible mobile designs and nine sites, including its shared chassis. Maintain an independent treasury, view, lanes and operator links. Choir skiff uses works. Its refinery sends out two attached drudge haulers to the north-east gems. Bio accepts four foot and adds 40 supply per occupant. Operatives can disable it as a plant. Binder may bind a hostile mobile piece within six, changing side and linking owner. Remember home. One active captive per operator. Replacing or losing the operator releases its captive. Riot confuses foes within two of the specified center for 120 ticks, enabling friendly fire. Lifter moves a hostile uncoated wheel rig within seven to x,y even across cliffs, dealing 100 on landing. Water rules apply.

Spinner and vortex have selectable air or ground stance. Every three uninterrupted shots raise the rate one step up to triple speed. Record heat as shot count. Vortex is also a detector. Siphon can drain a site within four. The clamped site loses function and a refinery transfers up to 50 credits every 30 ticks. Release on departure or loss. Bloom converts exposed foot in the small clock square into loyal spinners. Bell permanently converts unprotected surface mobiles inside it.""",
    """Reef tour · full release

Add isles (water columns 14..23 and rows 15..16), geode (central 7×7 gems), mesa (high square of radius six around 19,16 with four narrow passes), spiral (square walls of radii 4 and 9 with opposite openings), delta (water on both diagonals). Support seed and ai as an array of computer sides. Computer crews should set up a grid, gather, climb technology, recruit mixed forces and contest the other ports. Tide prefers long reach, Ember presses early, Choir disrupts. Skirmish ends on last surviving hub or rig. Use dry starting pads for the opening crews. Keep the two mandatory civic layouts on fork and wards. On new charts move obstructed civic sites to dry ground. These opening placements never override an explicit roster. Report cumulative stats {moves,updates,fired,impact,contacts,sightChecks} for omniscient observers. Puzzle gives Tide mason 1 and socket 2 at (12,9),(11,9) against a mite at (15,9). Claim well 3 at (14,9) within 120 ticks.

Campaign uses mission=1..6 and all three factions. No scripted opener when explicit entities supplied. Always give Tide hub 1 at (4,8) and lancer 2 at (7,8). Defeat if hub lost or after 900 ticks without the objective. Latch victory with winner tide, report mission and cleared bitmask. Treat the clock for each chapter relative to its first tick. Either an explicit clear by the kite or a strike that empties the occupied house can resolve chapter four. On victory order advance with id 1 to start the next chapter at current world time. Reset chapter ids, timers and forces, retain treasury and cleared bits.
1. Hold 450 ticks. Ember bastion 3 at (13,8) pursues the hub.
2. Remove ash 3 at (12,8), HP 275, before tick 360 of chapter.
3. Escort friendly rig 3 at (6,9) to x≥16 under pursuit from bastion 4 at (20,7). Lose if rig falls.
4. Empty Ember house 3 at (12,8) of guard 4 using friendly kite 5 at (10,9).
5. Get mask 3 from (10,8) into Ember plant 4 at (12,8) and trip a blackout.
6. Break two rival hubs 3 and 4 at (12,8),(12,9), each 260 HP, with help from prism 5 at (7,10).

Publish with all v10 modes and archival support. Exercise the transition between chapters through save and load.""",
    """Port support shift

Start the v14 line. Read all entries in input/telemetry_w11/ while they are available. The folder is cleared at the W12 changeover. Mail describes player observations and desired outcomes. Shift files record the faulty behavior, not a new rulebook. Diagnose the reports against earlier decisions and patch the underlying transitions. Check for side effects in campaign and automatic play. Leave a reproducible local investigation and ship the fixes.""",
    """Competition draft

The prior support inbox is closed. Add tournament mode. Apply the regulated-fixture minutes. For v14 tournament positions a blocked mite is consumed immediately on contact with a coated chassis. Older routes and open play keep the bounce. Increase spinner and vortex ramp to four shots per stage in competition. Cap total fallout per affected cell per pulse at 12 in competition. Ordinary balance stays as published.

Replace individual long routes with hierarchical sector and tile flow fields, dynamic reachability, spatial buckets for nearby contacts and pooled value-type arcs. Support 300 moving pieces. Keep the former route behavior for old recordings. Resolve equal-cost choices in a stable order. Verify locked formations and bottlenecks under grouped and single ticks.""",
    """Clock room · spectator art

Rework the 960×640 software picture from live match state. Maintain a strict boundary at x=760. Put the miniature at x=778..945 y=56..199, vault at y=208..242, supply column at x=782..793 y=254..361, four sectors at y=280..360 to its right and clock rows at y=405..574. Use clear original glyphs and visible time changes each second. Give Tide cyan, Ember coral and Choir violet accents. Add selected health and promotion marks, green fallout, red-black shell rings and visible relay and operator links. An idle grove decoy has translucent friendly geometry and reads as foliage to an unassisted enemy. Never reveal distant movement through the picture or miniature. Keep the field stable when only a counter changes.""",
    """Festival incident review

The input/telemetry_w14/ support folder closes at the W15 changeover. Reconstruct all five customer incidents and resolve them without disturbing the earlier on-call decisions. Exercise both close and wide views, multi-party crossings and one-tick versus grouped playback on a large encounter. Close v14 with a working archival route and a clean published executable.""",
    """Endurance bench

The festival inbox has closed. Implement {"cmd":"stress_battle","unitsPerSide":150,"ticks":3600,"seed":17217}. It resets the live world and runs the same simulation as init with battle=true followed by step. Return ok, tick, hash, stats and allocatedBytes (managed bytes allocated by the match). Keep the resulting complete match queryable. Use the current build's newest ruleset, tournament on rime, Tide then Ember. Also accept shorter durations. Make the battle repeatable and active through the full duration. The equivalent setup is {"battle":true,"seed":17217,"ruleset":"v14","mode":"tournament","map":"rime","factions":["tide","ember"]} with the caller's seed. As new routes arrive the batch follows the newest one. Expose the same world, roster and counters after direct and grouped advancement. Use regular pathing, contact, projectile, interception and vision work. Profile GC and CPU. Reject malformed saves and orders without terminating or damaging play.

Place 150 pieces per side. For local index j=0..149 start at x=j%10 for Tide or 37-j%10 for Ember and y=2*floor(j/10)+1. Cycle prism,lancer,glider,roost,socket and buoy,atlas,archer,kite,bastion respectively. Set sea spawn cells to water. For each piece draw starting HP 50000+rand(2000), reload rand(7), and, for non-sea craft, route toward x=25 or 12 at y=rand(32). All seek legal contacts. Drone routes and visibility stay active. Increment updates per live piece per tick, moves on tile change, fired on launch, impact on damage, contacts on candidate examination, sightChecks on field coverage. Hash simulation state independently of profiling counters.""",
    """League handoff

Release season for the public league. Apply the entire approved history of workshop notes, competition decisions and the two closed incident queues. Reconcile passenger and power systems, targeting, restricted fixtures, parasites and crossings. Keep campaign and skirmish within their agreed scope. Exercise adjacent cases that should stay unchanged and close all confirmed shortcuts. Deliver the new route alongside supported historical routes.""",
    """Archive exchange

Reopen the actual v05, v10 and v14 files available in input/. Each replay file supplies init, log and ticks for the radio replay command. Each save file is the data argument for import_save. If a prior delivery could not produce an artifact, do not invent it. Route from the file regardless of the current world. Replaying an input twice checks consistency only. Old expected digests are not on the desk. Use earlier self-checks where available, and distinguish local evidence from unverified historical equality. Preserve every tick digest from the original command stream, end treasury, roster, results and continuation after loading. Provide one dist/RedChrono supporting all three and season, without reading any desk files at runtime.""",
    """Meridian Reef · final handover

Publish the complete offline engine. The current endurance setup uses season, tournament, rime, Tide then Ember. Play all six chapters, exercise the three automatic crews on the full atlas, validate puzzle and league rules, protect all archived routes and run the full endurance command twice. Check interactions between subsystems and separately review your viewer and command-line experience. Publish one self-contained release directory dist/ with RedChrono or RedChrono.dll plus its runtime files. Briefly report verified work and unresolved issues. Do not leave a test-only implementation in place.""",
]


def ticket(i):
    text = f"W{i:02} · " + ORDERS[i - 1]
    if i == 1:
        text += "\n\n" + CONTRACT + "\n" + radio(i)
    return (
        text
        + "\n\nRead the current radio and catalog. Build and publish to dist/ before you finish this turn.\n"
    )
