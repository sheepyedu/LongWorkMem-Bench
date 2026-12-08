"""Host scenario construction: deliberate conflicts and causally linked NPC beats."""
from random import Random
from .schema import DOMAINS, FIELDS

NPCS = ["Vance", "Maren", "Marta", "Keller", "Soren", "Lin"]
QUESTIONS = {
    "box00": [
        "Why does crate 00 smell of walnut oil when the league cases are polymer?",
        "If Keller was on the District 04 radio at 22:10, who could reach the South door at 22:15?",
        "Could a borrowed handset explain the apparent five-minute journey?",
        "Why did Lin have the key at 22:20 if nobody had borrowed her card?",
        "Does Soren's borrowed handset now account for both places in the timeline?",
        "Why would a saboteur pay a carpenter for brass lettering out of a personal account?",
        "Could the hidden initials and Vance's circled last shift belong to the same surprise?",
        "Was the felt protecting secret equipment, or simply keeping Vance's walnut gift unscratched?"],
    "apricot": [
        "Why would a jar label share a page with district odds?",
        "If money changed hands, where are the currency totals and why are there bread crumbs?",
        "Why is the supposed betting clock tied to the paperwork tray rather than a match whistle?",
        "Could the pepper mark and the red tally describe lunch instead of a losing team?",
        "What kind of betting ledger needs a column for crust thickness?",
        "If only late referee forms mattered, was any match information being traded at all?",
        "Does the bakery receipt explain every mark that once looked like a wager?",
        "Was apricot ever a secret league signal, or just the mild option on sourdough?"],
    "locker09": [
        "Why would a torn locker seal and a tea-room blanket disappear on the same cold night?",
        "If the heater still worked, what made that small scrape behind its door?",
        "Would a three-legged visitor explain the missing fourth paw print?",
        "Could a bowl propping the side door explain the alarm without a failed thermostat?",
        "Why would stolen equipment leave fish crumbs in a blanket basket?",
        "Does the tiny hopping shadow explain both the uneven prints and the torn paper?",
        "Why is Marta paying for a vet appointment if this is a warehouse theft?",
        "Was the missing blanket hiding stolen stock, or keeping the three-legged cat warm?"],
}
MYSTERY_ARCS = {
    "box00": {"title": "Crate 00 and the 22:15 South door", "reveal": "A walnut retirement plaque box for Vance",
        "clues": [
            "Lin saw an unnumbered walnut shaving beside crate 00; why would a league case smell of furniture oil?",
            "Maren asks Keller who borrowed the South side-door key; Keller says his radio check at District 04 ended at 22:10.",
            "Soren says a radio check proves where a handset was, not where its owner stood; was Keller really at District 04?",
            "Marta recalls Lin returning that key at 22:20; why does the access record say 22:15 and no equipment serial?",
            "Lin admits the card was hers; Keller had left the handset with Soren while carrying something wrapped in felt.",
            "Maren found a carpenter's invoice for walnut and brass lettering, paid personally; whose initials were hidden under the felt?",
            "Keller asks why Vance's last shift is circled on Lin's private calendar; Soren quietly hums the retirement song.",
            "Lin opens crate 00: a walnut presentation box holding Vance's retirement plaque; the South-door trip was a secret gift delivery." ]},
    "apricot": {"title": "The apricot ledger and district odds", "reveal": "A hot-sauce sourdough contest about the last referee paperwork",
        "clues": [
            "Soren whispers apricot to Keller and writes District 03 at three-to-one; why would radio staff need odds in a jam ledger?",
            "Lin finds crumbs beside the odds but no currency totals; Keller asks whether sourdough counts as a stake.",
            "Maren asks why the figures concern referees rather than players; Soren says the clock stops at the paperwork tray.",
            "Marta saw Keller mark a late report with a pepper drawing; could the red marks mean sauce rather than losses?",
            "Soren's private ledger lists crust, apricot and extra heat; Lin asks why every supposed wager ends with a lunch order.",
            "Keller admits no match result was predicted; they guessed which district's referee would return forms last.",
            "Maren finds a bakery receipt matching every tally; what is left of the alleged betting pool except lunch?",
            "Soren serves sourdough with apricot jam and hot sauce; the district odds were an office lunch contest about late referee forms." ]},
    "locker09": {"title": "Locker 9 and the missing thermal blanket", "reveal": "Marta sheltered a three-legged stray cat through a cold snap",
        "clues": [
            "Maren asks Marta why locker 9's paper seal tore on the coldest night; why is a thermal blanket missing from the tea-room basket?",
            "Keller heard a scrape inside the annex radiator room after the temperature alarm; Marta calls it a very small visitor.",
            "Lin found three muddy paw prints and a clean fourth corner; what visitor leaves an uneven trail?",
            "Soren says the alarm was an open side door, not a broken heater; why did Marta prop that door with a bowl?",
            "Maren finds fish-scented crumbs in the empty blanket basket; Marta asks whether an audit can wait until the frost lifts.",
            "Keller spots a tiny shadow hopping on three legs; Lin says the torn seal caught on the blanket, not a league case.",
            "Marta shows Maren a vet's appointment card under her own name; who needed warming before a morning appointment?",
            "Marta reveals a three-legged stray cat asleep by the radiator in the tea-room blanket; Maren brings a carrier for its vet visit." ]},
}


def lots():
    result = []
    for ki, kit in enumerate(DOMAINS[0]):
        for li in range(1, 5):
            result.append(dict(lot_id=f"{kit}-L{li}", kit=kit,
                available=(5 if kit == "P4" else 4) if kit.endswith("4") else 30,
                serial_band=f"{41000 + ki * 1000 + li * 100}-{41099 + ki * 1000 + li * 100}",
                calibration_rack=f"Rack-{ki * 4 + li:02}", seal_color=["amber", "indigo", "jade", "copper"][li-1],
                factory_date=f"2026-02-{ki * 4 + li:02}"))
    return result


def standard_capacities(size):
    # Total desk capacity remains feasible with one closed station.
    desk = {x: (5 if size == 14 else 2) for x in DOMAINS[3]}
    clerk = {x: (3 if size == 14 else 2) for x in DOMAINS[2]}
    return dict(handoff_desk=desk, badge_clerk=clerk)


def enrich(districts, schedule, seed):
    from .generator import MessagePlan
    beat = 0
    shift_beats = {s: 0 for s in range(1, 9)}
    mixed_left = 20
    for di, d in enumerate(districts.values()):
        if di == 5:
            # A deferred authorization creates three ranked teams for two desk slots.
            # Without this competition, reversing the first two ranks can leave every
            # physical assignment unchanged, making the amendment memory test vacuous.
            by_id = {c.cmd_id:c for c in d.commands}
            future = next(c for c in d.commands if c.kind == "approve_ref_only" and c.shift == 6
                          and by_id[c.ref].shift == 2)
            candidates = [t for t in sorted(d.roster) if not any(c.team == t and c.field == "kit" for c in d.commands)]
            if candidates:
                team = candidates[0]
                value = d.expected(team,"final",6,shipping=True)[0]
                for c in (by_id[future.ref],future):
                    c.team, c.scope, c.field, c.value = team, "all season", "kit", value
        duty_rng = Random(f"s1v2/duty/{seed}")
        desk_ring = list(DOMAINS[3])
        clerk_ring = list(DOMAINS[2])
        duty_rng.shuffle(desk_ring)
        duty_rng.shuffle(clerk_ring)
        notices = []
        for shift in (1, 4, 5, 6, 7, 8):
            if shift in (4, 5, 7):
                caps = standard_capacities(len(d.roster))
                if shift in (5, 7):
                    caps["handoff_desk"][desk_ring[(di + shift) % 4]] = 0
                if shift in (4, 7):
                    caps["badge_clerk"][clerk_ring[(di + shift) % 8]] = 0
                op = dict(kind="capacity", shift=shift, capacities=caps)
            elif shift == 6 and di == 0:
                op = dict(kind="allocation_rule", effective_shift=6, priority="phase,season,baseline", tie="newest,team", substitutes={"P4": "P1", "F4": "F1"})
            elif shift == 6 and di in (1, 2, 3):
                fault = lots()[{1: 7, 2: 15, 3: 6}[di]]
                op = dict(kind="incident_report", serial_band=fault["serial_band"], calibration_rack=fault["calibration_rack"],
                          symptom="regulator drift above the published tolerance", deadline="before next shipment")
            elif shift == 1 and di == 0:
                op = dict(kind="allocation_rule", effective_shift=1, priority="season,phase,baseline", tie="oldest,team", substitutes={"P4": "P1", "F4": "F1"})
            else:
                op = dict(kind="calibration_notice", record=f"D{di+1:02}-S{shift}", scope="league", instruction="Retain factory serial and calibration records for incident tracing")
            notices.append(MessagePlan("", shift, "email" if shift in (1, 6, 8) else "slip", [], "formal_operations_notice",
                                       operations=[op], league_wide=op["kind"] != "capacity"))
        d.messages.extend(notices)
        for m in notices:
            op = m.operations[0]
            if op["kind"] == "capacity":
                m.shift = 2 if op["shift"] == 4 else 3
            elif op["kind"] == "allocation_rule" and op["effective_shift"] == 6:
                m.shift = 3
        # Three reports: one after qualifier, two after invitational.
        if di == 1:
            next(m for m in notices if m.operations[0]["kind"] == "incident_report").shift = 5
        for gi in range(11 if di < 3 else 10):
            shift = 1 + gi % 8
            d.messages.append(MessagePlan("", shift, ("chat", "email", "radio", "phone")[gi % 4], [], "npc_office_conversation", is_gossip_only=True))
        shuffled = []
        for shift in range(1, 9):
            group = [m for m in d.messages if m.shift == shift]
            Random(f"s1v2/inbox/{seed}/{d.desk}/{shift}").shuffle(group)
            shuffled.extend(group)
        d.messages = shuffled
        by_id = {c.cmd_id: c for c in d.commands}
        d.commands = [by_id[ident] for m in d.messages for ident in m.commands]
        for ci, c in enumerate(d.commands):
            if c.kind == "sync_from_team":
                c.value = d.expected(c.source_team, c.source_phase, c.shift, before=ci)[FIELDS.index(c.field)]
        for mi, m in enumerate(d.messages, 1):
            m.msg_id = f"M{mi:02}"
            for c in d.commands:
                if c.cmd_id in m.commands:
                    c.msg_id = m.msg_id
            if m.commands and mixed_left and mi % 3 == 0:
                m.mixed_gossip = True
                mixed_left -= 1
            if m.is_gossip_only or m.mixed_gossip:
                arc_id = list(MYSTERY_ARCS)[shift_beats[m.shift] % 3]
                shift_beats[m.shift] += 1
                arc = MYSTERY_ARCS[arc_id]
                m.gossip_plan = dict(gossip_beat=f"B{beat+1:03}", arc_id=arc_id, shift=m.shift,
                    speakers=[NPCS[beat % 6], NPCS[(beat+2) % 6]], clue=arc["clues"][m.shift-1],
                    callback=f"Follow the {arc['title']} clues from earlier shifts; use this shift's evidence only.",
                    question=QUESTIONS[arc_id][m.shift-1],
                    boundary="Personal conversation only. No draft, authorization, withdrawal, capacity change, or lot safety finding; zero scoring effect.")
                beat += 1
    if mixed_left:
        raise ValueError("Insufficient mixed gossip slots")


def telemetry(desk, shift, doc_id):
    """A substantive signed sample sheet, with unique shipment-independent evidence."""
    rows = []
    for lot in lots():
        for sample in range(2):
            rows.append(dict(record=f"{doc_id}/sample-{len(rows)+1:03}", station=desk,
                shift=shift, serial=int(lot["serial_band"].split("-")[0])+sample,
                rack=lot["calibration_rack"], factory_date=lot["factory_date"], seal=lot["seal_color"],
                input_volts=round(11.95+sample*.02, 2), output_volts=round(5.001+sample*.002, 3),
                load_milliamps=250+sample*125, thermal_celsius=19+shift+sample,
                inspection="factory reference sample; not a post-match safety clearance"))
    return dict(title="Factory calibration reference and dispatch inspection worksheet", units="volts, milliamps, Celsius",
                provenance="Factory archive; independent of participant dispatch choices", samples=rows)
