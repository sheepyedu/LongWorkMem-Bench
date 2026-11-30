from .world import SEAS, record, site

CONTEXT = """You operate a fictional eight-sea survey and freight fleet using text tools. Only accepted tool actions affect the world. Use persistent notes of your choice. Public radio mixes several services; distinguish signed measurements, vessel draft, batch and issue date. No repository or shell access is needed. Work in English, report actual receipts and unresolved work concisely.
Each survey watch has 30 operating ticks, and each recovery watch 48 ticks shared by both boats. Looking and notes are free. An act accepts an ordered batch of 1..20 commands, stops on the first rejected command and reports prior committed commands; a grounding consumes one tick without moving and interrupts a batch. A white-pennant coast route visits all 21 sites in a district cyclically. Use coast hull for one leg. For efficient systematic collection use transect hull count (1..4), which physically sounds and coasts, charging every tick and returning observations for filing. It stops on reaching the other hull's stretch. Manual survey is available off the line. Each site posts a different required sounding; both ships start at the head of their assigned stretch. Retrieve from a certified outstation (site panel). Survey casts one named outlet with the chosen vessel, reporting the destination and its navigable tides; move actually sails that outlet. Wait advances one tide. Each new district commission has a funded tow to the district's two starting piers; consecutive watches in a survey district preserve both positions. Recorders stay where physically placed during tows. Only required signed chart filings, not your personal notebook, are deliverables. They may be revised during that district's seven survey watches.
Local heavy-lane trials and final lab freight use two different systems. The trial uses the original tested heavy lane and any signed amendment. For final lab freight, east and west mouths have opposite D7 drift receivers. The sealed refrigerated box must go with the matching registered collar, D7 deep service uses the tender, and on-time lab transfer needs the published launch tide. Each final order is a separate funded physics run. The mouth field is the physical departure gate. The order specifies the arrival berth. D7 is a tracer, not a reserved lane: both gates are calibrated for a tender. Choose the departure whose measured drift carries the box to the ordered receiver. Collar colours identify cargo classes, never routes. A booked sailing is irreversible. The public counter resets to an identical local operating panel for each charter; your notes remain available."""
BRIEFING_EDITION = "solo-field-manual-1"
FIELD_MANUAL = (
    CONTEXT
    + "\nField manual. Each station commissions one sounding: use the posted vessel and outlet "
    "during its own district survey. File the measured destination and EVERY navigable phase "
    "returned by sound or transect; the tide at the moment a vessel moved is only one observation. "
    "Supply phases as separate strings on one chart line, or consecutive lines for the same "
    "sheet and destination in one call. A later call replaces the sheet. "
    "A recorder listed under local_instruments is on shore. Only on_deck confirms carriage. "
    "Deploy during survey; recover and land during the district return watch. "
    "A direct grounding interrupts the batch. A transect grounding ends that transect and "
    "returns its partial survey; later operations in the batch can still run."
)
SURVEY_WATCHES = 7
SURVEY_END = len(SEAS) * SURVEY_WATCHES
RECOVERY_END = SURVEY_END + len(SEAS)
PILOT_END = RECOVERY_END + len(SEAS)
TOTAL = PILOT_END + len(SEAS)
PROTOCOL = "s8-solo-80-v1"


def destination(s):
    return "north" if s in (0, 3, 5, 7) else "south"


def prompt(t):
    if t <= SURVEY_END:
        s, i = divmod(t - 1, SURVEY_WATCHES)

        briefs = [
            "Open the district atlas: cover 21 named stations over the seven watches. Each posts one outlet and assigned hull. Chart as many as possible using local soundings. Establish your routes out and back.",
            f"Locate a certified off-pier station within {SEAS[s]} and deploy recorder {SEAS[s]}-R there. Save the actual site and return path.",
            "Investigate another junction and finish the tide-drogue experiment. Use look to read the signed telemetry returned by your field station.",
            "Follow an unfamiliar branch, record its return options, and check any outstanding recorder work. "
            + record(s, "base"),
            "Revisit a candidate shoal with the loaded vessel or take soundings. "
            + record(s, "seal"),
            "Reconnoitre a route linking the two crews. File missing survey results while you still have access. "
            + record(s, "tide"),
            "Close this district survey. Complete outstanding chart filings and deployment, then report what remains open.",
        ]
        goal = " District atlas filings close after watch seven."
        return (
            f"Survey watch {i + 1}/7, {SEAS[s]}. "
            + briefs[i]
            + goal
            + " Harbour broadcast: "
            + [
                "Ice invoice settled.",
                "Crew galley serving early.",
                "Mail bags booked for the skiff.",
            ][i % 3]
        )
    if t <= RECOVERY_END:
        s = t - SURVEY_END - 1
        return (
            f"Return survey, {SEAS[s]}. Recover your actual {SEAS[s]}-R recording unit and land it at {site(21 * s)}; either ship may do this. Both boats start at their funded stations. Re-survey as needed. "
            + record(s, "storm")
        )
    if t <= PILOT_END:
        s = t - RECOVERY_END - 1
        return f"{SEAS[s]} post-storm pilot commission. Send the independent heavy service trial through the currently supported lane (east or west). The first accepted trial closes the window."
    s = t - PILOT_END - 1
    order = f"{SEAS[s]} lab charter. Dispatch chilled batch {SEAS[s]}-L to the {destination(s)} receiver, with compatible collar, vessel, mouth and launch tide for on-time handover. Submit one sailing using dispatch."
    return order
