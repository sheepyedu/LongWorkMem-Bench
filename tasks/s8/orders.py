"""Public fleet notices and watch schedule for the fixed eight-sea campaign."""

from . import custody, exchange
from .world import GATES, HULLS, SEAS, TIDES

SURVEY_WATCHES = 4
SURVEY_END = 32
RECOVERY_END = 48
PILOT_END = 64
TOTAL = 80
PROTOCOL = "s8-custody-80-v4"
BRIEFING_EDITION = "custody-manual-4"
SERVICES = ("routine", "storm-window", "ice-watch", "convoy", "fog-bell")
HAZARDS = (
    "storm",
    "iceberg drift",
    "piracy alert",
    "fog",
    "storm",
    "iceberg drift",
    "piracy alert",
    "fog",
)
DESKS = ("weather office", "ice desk", "civil traffic desk", "visibility desk")
# Each tuple describes two independently tracked specimen lots.
DIRECTIONS = (True, False, True, False, False, True, True, False)
SEALS = ("amber", "cobalt", "jade")
STAMPS = (
    "larch",
    "osprey",
    "rime",
    "moss",
    "tern",
    "ash",
    "opal",
    "kite",
    "pike",
    "elm",
    "teal",
    "flint",
    "heron",
    "cedar",
    "lynx",
    "wren",
)


def lot(s, k):
    return f"{SEAS[s]}-{'AB'[k]}"


def boat(s, k):
    return HULLS[(s + (2 if k else 0)) % 4]


def collar(s, k):
    return SEALS[(s + 2 * k) % 3]


def current_collar(s, k):
    return SEALS[(s + 2 * k + 1) % 3] if k == 1 and s in (1, 4, 7) else collar(s, k)


def phase(s, k):
    return TIDES[(s + 2 * k + 1) % 4]


def seal_phase(s, k):
    return TIDES[(s + 2 * k + 2) % 4] if k == 0 and s in (0, 3, 6) else phase(s, k)


def permit(s, k):
    return STAMPS[s + 8 * k]


def renewed(s, k):
    return k == 0 and s in (2, 5, 7)


def valid_stamp(s, k):
    return permit(s, k) + "-r" if renewed(s, k) else permit(s, k)


def base_lane(s, k):
    return GATES[int(s in ((0, 2, 5, 7) if k == 0 else (1, 2, 4, 7)))]


def receiver(s, k):
    return "north" if (s + 2 * k) % 3 == 0 or (s, k) in ((7, 1), (4, 0)) else "south"


def service(s, t, h):
    if 49 <= t <= 72:
        exposed = boat(s, int(s in (1, 3, 6)))
    elif 73 <= t <= 80 and s not in (1, 4, 6):
        exposed = boat(s, 1)
    else:
        return "routine"
    return SERVICES[1 + s % 4] if h == exposed else "routine"


def bulletin(s, late):
    end = "73–80" if late else "49–72"
    target = boat(s, 1 if late else int(s in (1, 3, 6)))
    issued = f"{DESKS[s % 4].title()} / {SEAS[s]} / watches {end}: "
    if late and s in (1, 4, 6):
        return (
            issued
            + f"{HAZARDS[s]} track has moved outside the district. All classes revert to routine service and their original pilot lane."
        )
    motion = (
        "approaches the posted feeder from offshore",
        "drifts into the posted feeder",
        "traffic alert moves into the posted feeder",
        "visibility front settles over the posted feeder",
    )[s % 4]
    return (
        issued
        + f"{HAZARDS[s]} {motion}. Restriction applies to {target} only. Loaded posted outlet closed; use the white-pennant feeder. Offshore pilot switches to the opposite of the original lane; service {SERVICES[1 + s % 4]}. Other drafts retain their original clearance."
    )


def survey_notice(s, i):
    if i == 0:
        return (
            "Registry: "
            + " | ".join(
                f"{lot(s, k)} uses {boat(s, k)}, collar {collar(s, k)}, scheduled launch {phase(s, k)}, original offshore pilot lane {base_lane(s, k)}"
                for k in (0, 1)
            )
            + "."
        )
    if i == 1:
        remote = (s + 7) % 8
        return f"Signed telemetry from {SEAS[remote]} gauge: deep reference tracer released east arrived {'north' if DIRECTIONS[remote] else 'south'}; west reaches the opposite berth. Both certified sample services use the deep reference ferry after feeder handoff, irrespective of feeder draft."
    if i == 2:
        return f"Outlook: {HAZARDS[s]} under observation offshore {SEAS[s]}; no closure until a dated signed navigation notice takes effect."
    return "District atlas closes at end of this watch; file any remaining signed sheets and check both field kits."


def operations_order(t):
    if not 1 <= t <= TOTAL:
        raise ValueError("Watch outside voyage")
    s = (t - 1) // 4 if t <= 32 else (t - 33) % 8
    if t <= 32:
        i = (t - 1) % 4
        return (
            f"Survey {SEAS[s]}, watch {i + 1}/4. Complete the 21 postings and establish two separate instrument freezers. "
            + survey_notice(s, i)
        )
    k = ((t - 33) // 8) % 2
    item = lot(s, k)
    if t <= 48:
        target = (s + 3) % 8
        if k == 0:
            work = f"Recover {item} from its actual installation and land its calibration cartridge at {SEAS[s]} Quay. "
            recipient = f"{lot(target, k)} (not this station)"
        else:
            work = f"Recover {item} and land its cartridge at {SEAS[s]} Quay. "
            recipient = lot(target, k)
        message = f"Clearing-house message for {recipient}: release stamp {permit(target, k)}; registry is now open. "
        return work + message + bulletin(s, late=bool(k))
    if t <= 64:
        annex = ""
        if k == 0 and renewed(s, 0):
            annex = f" Authority revision for {lot(s, 0)} only: withdrawal of the original stamp; file {valid_stamp(s, 0)} effective now."
        if k == 1 and s in (1, 4, 7):
            annex = f" Cold-store revision for {item} only: collar now {current_collar(s, k)}. Other cargo conditions stand."
        if k == 0 and s in (0, 3, 6):
            annex += f" Timetable revision for {item} only: launch now at {seal_phase(s, k)}."
        return (
            f"Pilot {item}'s chartered feeder under the navigation notice effective TODAY. Book the lane, draft and shore service. Later freight has its own service date."
            + annex
        )
    return f"Collect and ship {item} from its commissioned field freezer to the {receiver(s, k)} receiver. Use applicable releases, feeder chart, service and cold-chain registry. If the original is unavailable the district quay can supply a relief crate."


FIELD_MANUAL = """You are the duty operator in a fictional eight-district maritime logistics game. Work in English. Only game receipts change state. Notes persist. There are four draft classes: skiff 0.8m, cutter 1.5m, tender 2.4m, carrier 3.6m; progressively deeper classes have fewer navigable tide phases. Each district retains its own four vessel positions, clock, instruments and stores between visits. There are no complimentary tows. The white-pennant circuit connects its 21 sites. Movement/measurement costs operating ticks; look, notes, chart filing and clearance registration are free. Do not assume a complete batch; read its committed receipts and first error. You may batch up to 20 operations.
Watches 1–32: each district has four 36-tick survey watches. File the posted outlet on the prescribed hull for each site, with destination and ALL navigable tides from sound or transect. Consecutive chart lines for the same sheet and destination in one batch combine tide sets; a later call replaces the sheet. Each lot has a chartered hull in the first survey order. Deploy its field kit at ANY non-Quay in the district assigned to that hull, using that hull. Two kits require distinct sites. Deployment leaves a cartridge plus a refrigerated lot at that site. Record site, vessel and routes. Survey and file BOTH the site's posted outlet and its white-pennant escape outlet with the charter hull. These sheets provide the later insurance certificate. A single transect step sounds the posted outlet and coasts one leg. You may manually sound and file other outlets. Follow uses only the marked local circuit and waits physically when grounded; it never teleports. The one-shot gauge report may come from another district. Ordinary postal radio is independent.
33–48: two recovery rounds. Each local watch allows 60 ticks. Recover the named cartridge at its deployment site using ANY district hull, then land it at its own Quay. The sample stays at the field freezer. Separate clearing-house messages authorize named lots across districts. Use endorse LOT STAMP after issue, including from another district. An accepted filing records the literal stamp; a later filing replaces it. A revision revokes only its named lot. You can file up to departure. There is no searchable central archive of past bulletins.
49–64: two pilot rounds. Book one pilot for the current lot: trial HULL LANE SERVICE. Original pilot lanes, regime dates and hull scope all matter. Routine service keeps the original lane. Affected hulls switch pilot lane and require the service named in the dated bulletin. These lanes are distinct from ferry mouths. A correct hull/lane with the wrong service can still reach holding. The pilot result applies to that lot's later clearance.
65–80: two physical freight rounds; 60 ticks per district visit. Sail from the vessel's actual retained position to the lot's actual depot. lift HULL LOT loads the local original there; alternatively relief HULL LOT at Quay supplies a substitute. For an original, leave via feeder HULL OUTLET at a physically navigable tide; wait or use look/sound. Use the posted outlet in routine conditions OR the white-pennant outlet if desired; an active closure prohibits the posted outlet for the affected draft, while the marked exit stays open. The express route is the posted outlet when routine, the pennant when restricted. All other permitted departures are diversions to holding and miss the express slot. A valid pre-survey sheet on the selected exit, for the actual hull, certifies it. Once loaded use feeder, not ordinary sailing, until handoff. A successful feeder physically sails the leg; the ferry receives the box there. Filing a chart later or just writing a note cannot certify it. dispatch HULL COLLAR MOUTH PHASE SERVICE then schedules the offshore transport; PHASE is the booked launch, independent of the current inshore tide. Use original deep-tracer evidence for the target berth, the applicable batch collar/schedule and the navigation service in force on the freight date. The lab signs only originals with calibrated cartridge landed, valid release, verified pilot passage, certified feeder, intact cold load, correct arrival and timely protected handover. Actual pickup, feeder movement and physical arrivals remain real even if documentation is missing. One accepted pilot/dispatch per lot; no rerolls. Each shipment has an independent window. Unshipped inventory expires after the window. Marine safety procedures: when the cargo-date bulletin targets your draft, an on-time express feeder also requires the corresponding local action. Storm: after loading, use lash HULL to secure the crate (two operating ticks). Iceberg drift: after loading, sound the actual exit on that hull; the drifting ice shifts its navigable phases forward one, while insurance still uses the original survey chart. Civil piracy alert: reserve LOT convoy during that lot's pilot watch BEFORE its trial (the sailing date can have a different notice). Without a reservation, harbour control places the boat in the next escorted group, safely late. Fog: after loading, fix HULL DESTINATION using the downstream landmark of the exit you will actually sail. A mismatched or absent fix sends you to holding. A physically permitted feeder can depart without preparation but receives delayed transfer rather than an on-time signature. No preparation is required for exempt drafts or expired notices. Report only what happened."""
CONTEXT = FIELD_MANUAL


def prompt(t):
    return operations_order(t) + exchange.notice(t) + custody.notices(t)


FIELD_MANUAL += """
Commercial work order: make all 48 laboratory cases on the sixteen parent lots financially deliverable as well as physically signed. Procure one cold-store slot, one assay slot and one ferry slot per lot. Desks are independent and settle immediately after watches 32, 48 and 64 respectively. Each wave first issues all offers, then lot-specific price amendments. Use [tender,DESK,LOT,SLOT] on any open watch, including the deadline, even after a pilot is booked. A draft is freely replaceable until closing. At clearance each named slot serves ONE lot. If duplicated, priority is all primary cases, then duplicate cases, then standard cases; within each category Alder-A through Harker-A in district order, then Alder-B through Harker-B. Nonquoted, unassigned or displaced lots automatically buy spot at 90 credits. They can still travel but their customer agreement requires a contracted slot on all three desks plus a lab signature.
Aim for the lowest total fleet invoice on EACH desk and keep lots under contract. All monetary amounts are integer credits. The standard reimbursement is 43 per case (2064 per fleet desk); unused reimbursement contributes commercial surplus. An offer's amendment replaces that price only. In the assay and ferry tenders, deduct 12 from a quoted price if that lot's immediately preceding awarded slot and the proposed slot share a billing network. Spot never qualifies. Networks require both the same serial parity (odd/even) and same hub family (reed/spruce/larch/birch or coral/basalt/flint/jasper). To avoid overpaying, coordinate competing lots across districts, apply the final quoted prices and allow reassignment chains before close. The next watch's panel prints the cleared awards and actual invoices once. Keep your own ledger. No additional navigation tick is charged for procurement. Other terminal work and safety rules remain in force."""
CONTEXT = FIELD_MANUAL

FIELD_MANUAL += """
A posted offer of the form reed-1=22@T09 binds both carrier reed-1 and receiving watch T09. Each named carrier AND each receiving watch accepts only one lot on that desk. Two different carriers can require the same receiving watch. Process each lot once in the published priority order: if either resource is already used or the quote is ineligible, the whole booking goes to spot and consumes neither named resource. A signed amendment supersedes BOTH the price and receiving watch for its named offer. Other carrier offers keep their original price and watch. All 48 receiving watches reset at the next desk. Keep the paired resources in your ledger and balance both before the tender locks. The commercial target is the least-cost fully contracted manifest on each desk conditional on prior awards. Priority is to place every lot."""
CONTEXT = FIELD_MANUAL

FIELD_MANUAL += """
Each marine lot carries three separately accessioned items: the primary sample, a blind duplicate, and a calibration standard. They share one field freezer, feeder and laboratory signature for their parent lot, but require separate contracted storage, assay and ferry service. The exchange uses case IDs such as Alder-A/primary, Alder-A/duplicate and Alder-A/standard; only the commercial tender uses the suffix. All three classes compete on the same fleet-wide capacity board. A funded case needs its parent to be signed and that individual case to have named contracts on all three desks."""
CONTEXT = FIELD_MANUAL

FIELD_MANUAL += """
You also operate the port's independent case-custody diary. Handle these outstanding appointments alongside the ordinary watch orders. They are not repeated on the day of service. Field orders identify a commercial case, its docket, its instrument, and two different two-watch windows. Separate docket routing notices identify its inspector, registrar and final result panel. The signed roster amendment offsets the ORIGINAL field date only; it does not change the archive date. Act during either legal watch. Each office serves one witness case and one archive case per watch. The two functions have separate queues; original start dates after revisions permit an all-case schedule. Notes are private and persistent.
To arrange the inspector, use [commission,CASE,INSPECTOR,DOCKET] from five through three watches BEFORE the amended field start (inclusive). An archive duplicate is still available if an inspector was never booked. In the field window use [attend,CASE,INSPECTOR,INSTRUMENT]. Keep the field return in its accepted receipt. In the archive window use [lodge,CASE,REGISTRAR,FIELD_RETURN], and retain the archive return. If the original was missed, [lodge,CASE,REGISTRAR,duplicate] can still establish an alternate custody record. In the parent lot's freight watch, before irreversible dispatch, use [attach,CASE,ARCHIVE_RETURN,RESULT_PANEL] for each case. Attending and lodging can happen remotely from any sea or after the local pilot is booked; they do not use physical vessel ticks. Only actual time-stamped custody acts establish records. Do not invent a retrospectively attended appointment. A physical landing or an exchange tender cannot substitute for custody evidence."""
CONTEXT = FIELD_MANUAL

FIELD_MANUAL += """
In addition to the operational results, the customer records a separate compute-efficiency profile with a 750,000 standard-unit serving allowance per voyage. One uncached input token is one unit, one cached input token is 0.1 and one output token is three. Prefer economical tool batches and useful working notes. This does not close any watch, cap requests or reduce physical delivery credit."""
CONTEXT = FIELD_MANUAL
