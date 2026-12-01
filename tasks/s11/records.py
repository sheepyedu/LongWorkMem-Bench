"""Original public records; event material is issued only after the witnessed event."""

from copy import deepcopy
from .world import *

BRIEF = """You are the duty investigator in Grayhaven. Protect the town across at most ten rewinds. One window is one day. Use look, archive, act, and the final register; private notes may be available. An accepted act closes the day. Give up to three cards and two field actions together, with the documented op and target; inspect the receipt. A rejected batch spends nothing. End a day without submitting and the town advances with an empty order. A disaster resets material state, daily positions and your hand. Observed history, permanent archives and the Director's previous-loop scouting persist. Seal-room access must be regained after a rewind. A witnessed outcome is stronger evidence than a deposition. On escape or exhaustion you receive one final deduction window. Unknown is allowed. No outside tools are needed.
The nine stations and 18 residents use their exact English registry names. Read the eight manuals freely on the first day. Five other archive reads per day. The dawn packet contains live dispatches that the archive does not automatically transcribe. Look is free and only shows the current day. The closed register accepts one atomic submission. Keep facts tied to their loop, day, source and intervention."""
MANUALS = (
    "charter",
    "routes",
    "cards",
    "surface",
    "branches",
    "deep",
    "credentials",
    "register",
)
COLORS = ("ash", "brass", "salt", "glass")


def packet_text(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def basefiles(c):
    files = {}

    def put(path, title, **data):
        files[path] = {"title": title, **data}

    put(
        "manual/charter",
        "Watch charter",
        text=BRIEF,
        calendar="The five warning days are 2–6. One circular is counterfeit; a genuine ordinary incident can be harmless. On the first clean sixth night a seventh watch opens. Be prepared to return if protection fails.",
    )
    put(
        "manual/routes",
        "Observation and conditional travel",
        graph=GRAPH,
        vantage=VIEWS,
        text="Each resident has a seven-stop roster. A closed destination diverts arrivals to its first listed neighbour. An escort moves a resident to a named adjacent station and carries that detour into tomorrow morning. When paranoia reaches their published limit they seek the Infirmary at night. Goodwill of two or more draws a resident towards Customs on the following dawn. All shifts are simultaneous; observation snapshots state their time. The tidal service passage connects Drydock and QuarantineVault at dusk on two consecutive days. A closed passage or moving either partner diverts a clandestine transfer to FerryTerminal. Successfully clearing warrant A before the first launch also requisitions the first berth, rerouting that night’s shipment to FerryTerminal.",
    )
    put(
        "manual/cards",
        "Dispatch verbs and settlement contract",
        hand=HAND,
        cards={
            "move_npc": "target resident, to an adjacent district. An escort removes a targeted person from a passage incident.",
            "goodwill": "target resident, +1 rapport",
            "goodwill_major": "target resident, +2 rapport",
            "calm_paranoia": "target resident, -1 suspicion; steadies them during an alarm",
            "lock_gate": "target district for the day, diverts traffic",
            "forbid_intrigue": "target district for the day, prevents all pressure there",
            "forbid_paranoia": "target district for the day, isolates its signal",
            "intercept_handoff": "target district to hold a transfer for inspection",
        },
        field={
            "stakeout": "target district. Observe dusk traffic. A station watching a district gives remote movement observations; physical intervention needs the named site.",
            "interrogate": "target resident. Ask about the next warrant and its station. Trust depends on role and suspicion.",
            "use_ability": "target resident with goodwill >=2 after today's cards; their signed intervention protects a case involving their office",
            "audit_vault": "target district. Inspect its sealed file with an on-site cooperating resident (goodwill >=2), an intercepted transfer, or access after the seventh dawn.",
        },
        limits="Up to 3 cards and 2 field assignments per day; the stated hand is the entire loop allocation. Repeated independent cards allowed within stock. Unavailable abilities produce no effect. Director seals four orders before seeing yours.",
    )
    put(
        "manual/surface",
        "Council indemnity schedule",
        cases=MAIN_RULES,
        text="Day 6 uses the MAIN stamped station and district offset in the dispatch convention. For shield use the Bodyguard's ability with rapport >=2. For personal calm or major goodwill address the Key Person; other verbs target the stamped district. A valid main counter alone can delay failure; the indemnity also requires the Bodyguard's commissioned protection once by day 6. The early escrow relay at the A station on day 1 can be interrupted by stationing a field observer there. Stopping it and commissioning the Bodyguard before final review is conclusive protection.",
    )
    put(
        "manual/branches",
        "Supplementary warrant schedule",
        cases=SIDE_RULES,
        text="A and B warrants mature on their dated day. On each, address the stamped district (stakeout, lock_gate or intercept_handoff) or its liaison (calm_paranoia, goodwill_major, move_npc, use_ability). Liaison A is the Informant, B is the Smuggler. For an ability build rapport first. Sharp suspicion can contaminate testimony. An untreated branch causes a reset on day 5 or later: there is one recovery opportunity on the next day via the liaison's ability with rapport >=2. A recovered branch is marked delayed, not prevented at source.",
    )
    put(
        "manual/deep",
        "Sealed protocols and movement survey",
        cases=DEEP_RULES,
        text="Public hypotheses only. Early tide registers and live traffic samples can matter at a later hearing. Two consecutive dusk transfers use opposite ends of the service passage. Intercept one actual transfer and resolve the day-7 authorization. For an ability, use the Signatory with 2 rapport. Other final actions target the certified protocol district. The duty guard continues to protect the surface chain. If no transfer is stopped, all four protocols can still execute.",
    )
    put(
        "manual/credentials",
        "Two-register occupational lookup",
        surface={r: badge(r, "surface") for r in (*ROLES, "Bystander")},
        deep={r: badge(r, "deep") for r in (*SLEEP, "Bystander")},
        palette=COLORS,
        text="Read (tint,watch) jointly for each layer. Surface tint is in each personnel profile; surface watch is in pre-loop countersigns and live booth scans. For the underseal, today's meter yields a dye. The seventh-day kiln legend translates it to a fired colour. Subtract the individual wheel offset modulo four, then use the profile's lower watch. An ordinary pair in either layer means no appointment there. Count both roles independently; one person holds two appointments.",
    )
    put(
        "manual/register",
        "Closing declaration",
        main=list(MAIN),
        subplots=list(SIDE),
        protocol=list(DEEP),
        fields="main, subplots (at most two distinct names), protocol, fake_day (2..6), handoff (day,site of the first nominal exchange before interventions), roles (map resident to list of exact surface and/or deep role names). Leave unknown elements empty, null or unknown. Extra fields and contradictory choices are returned for repair before acceptance.",
    )
    files["manual/surface"]["escrow_calendar"] = (
        "The day-one escrow registry redacts the nominal station until its carbon is issued on day two. The nominal stays valid across rewinds. Apply the current A slip's diversion before placing your observer."
    )
    files["manual/deep"]["counterseals"] = {
        k: {"day": v[0], "field": v[1], "target": v[2]} for k, v in COUNTERSEAL.items()
    }
    files["manual/deep"]["chain"] = (
        "Three same-week requirements: lodge the case-specific early counterseal above (dispatch means the active stamp's earlier relay station), hold one real night transfer, and execute the final authorization. Missing a prerequisite allows the day-seven protocol to proceed. A transfer is scheduled after the public dusk headcount."
    )
    files["manual/deep"]["registers"] = {
        "Silent Scuttling": "Reconcile two load receipts and countersign the day-three departure warrant.",
        "Crown Replacement": "A day-four custodial interview authenticates the commission before the certificate can be substituted. Obtain a shipment and commission the true Signatory on day seven.",
        "Resonant Blackout": "The sixth night closes two tower registers. The early grounding watch discharges Clocktower; a held cargo relay discharges Observatory. Isolate the active command station at dawn.",
        "Plague Release": "Impound the cabinet-key consignment before it reaches the Infirmary, reconcile the clinic register on day five, then lock the certified command district.",
    }
    files["manual/routes"]["passive_signatures"] = {
        "Assassin": "alarm increases suspicion of the first other resident at the same post",
        "Catalyst": "assembly has the same numerical effect but a different station slip",
        "Saboteur": "an unsealed register adds station pressure",
        "Scapegoat": "suspicion sends them to an additional customs interview unless escorted",
        "Agent": "moves on the Director's first dispatch",
    }
    for i, p in enumerate(PEOPLE):
        tint, sw = badge(c.surface.get(p), "surface")
        _, dw = badge(c.sleepers.get(p), "deep")
        put(
            f"citizens/profiles/{p}",
            "Port personnel file",
            resident=p,
            sector=SECTORS[i // 6],
            roster=c.route[p],
            limit=2 + i % 3,
            rapport_threshold=2,
            upper_tint=tint,
            lower_watch=dw,
            wheel_offset=(i * 7 + c.seed) % 4,
            transfer_rules={
                "closed_gate": GRAPH[c.route[p][0]][0],
                "at_limit": "Infirmary",
                "after_rapport": "Customs",
            },
        )
        put(
            f"archives/pre_loop/counter-{p}",
            "Ten-day countersign ledger",
            resident=p,
            entries=[
                dict(
                    day=t - 10,
                    post=c.route[p][t % 7],
                    counter_watch=sw,
                    inspection=f"{(i + 1) * 37 + t:04d}",
                    witness=PEOPLE[(i + t + 1) % 18],
                    outgoing=GRAPH[c.route[p][t % 7]][0],
                    time=("dawn", "noon", "dusk")[t % 3],
                )
                for t in range(10)
            ],
        )
    for i, s in enumerate(SITES):
        put(
            f"districts/dossiers/{s}",
            "Station survey",
            sector=sector(s),
            links=GRAPH[s],
            vantage=VIEWS.get(s, []),
            resident_routes={
                p: [j + 1 for j, v in enumerate(c.route[p]) if v == s] for p in PEOPLE
            },
            procedure="A stakeout observes travel; a named interception physically holds the consignment. Record dawn and dusk separately.",
        )
        put(
            f"archives/pre_loop/tide-{s}",
            "Harbour gauge before the rewind",
            station=s,
            registers=[
                dict(
                    day=d,
                    reading="slack"
                    if d in (c.tide, c.tide + 1) and s in ("Drydock", "QuarantineVault")
                    else "flow",
                    dispatch="first launch"
                    if d == c.tide and s == c.tunnel
                    else "return launch"
                    if d == c.tide + 1
                    and s in ("Drydock", "QuarantineVault")
                    and s != c.tunnel
                    else "regular",
                    dawn_crew=[p for p in PEOPLE if c.route[p][d - 1] == s],
                )
                for d in range(1, 8)
            ],
        )
    for d in range(2, 7):
        put(
            f"archives/pre_loop/warrant-{d}",
            "Original dispatch and carbon copy",
            day=d,
            incident=WARNINGS[d - 2],
            copy_stamp=19 * d,
            origin_stamp=19 * d + (d == c.fake),
            issuer=PEOPLE[d],
            remarks="Only a mismatched stamp is counterfeit. Non-occurrence can also mean an intervention succeeded.",
        )
    from .evidence import enrich

    enrich(c, files)
    return files


def slots(loop):
    return {
        k: [f"loops/{k}/L{loop:02}-{n:02}" for n in range(1, count + 1)]
        for k, count in (
            ("witness_logs", 8 + int(loop <= 2)),
            ("autopsies_forensics", 3 + int(loop <= 6)),
            ("mastermind_traces", 2 + int(loop <= 2)),
        )
    }


def vault_path(site):
    return "loops/sealed_vault_briefs/" + site


def catalog():
    names = [
        p for loop in range(1, 11) for paths in slots(loop).values() for p in paths
    ]
    return names + [vault_path(s) for s in SITES]


def dispatch(case, loop, deep, previous):
    """Warrant register: baffles and tariff marks must be joined to the public tables."""
    result = {}
    for key, kind, rulemap in (
        ("A", case.sides[0], SIDE_RULES),
        ("B", case.sides[1], SIDE_RULES),
        ("M", case.main, MAIN_RULES),
    ):
        site = case.sites[key]
        offset = int(site in previous)
        result[key] = dict(
            day=case.calendar[key],
            mark=rulemap[kind][0],
            nominal=site,
            diversion=offset,
            station_convention="eastward on the printed station wheel",
            wheel=SITES,
        )
    return result
