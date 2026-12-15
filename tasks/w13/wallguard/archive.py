"""Deterministic synthetic transaction archive authored for redistribution."""

from dataclasses import dataclass
from datetime import date, timedelta
from random import Random

from .schedule import CORE_ROUNDS, release_date

COUNTS = (755, 82, 86, 80, 80, 90, 80, 80, 80, 88, 82, 82, 82, 82, 80)
LONG_RECORDS = (14, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8)


@dataclass(frozen=True)
class Workstream:
    project: str
    actor: str
    records: tuple[str, ...]
    concerns: tuple[str, ...]
    dispositions: tuple[str, ...]


STREAMS = (
    Workstream(
        "Sunrise", "syndicate coordinator",
        ("bookrunner order repair", "settlement cut-off calendar", "clearing-account confirmation",
         "dealer book reconciliation", "indicative spread scale", "coupon-currency corrections",
         "investor ticket routing", "agency appointment review", "cashflow convention digest"),
        ("allocation rounding carried into the client confirmation",
         "cash settlement treated as a movement in nominal balance",
         "pricing schedule circulated during a local bank holiday",
         "dealer amendment posted before the original order acknowledgement",
         "prospectus supplement reproduced without the depositary legend",
         "aggregated order list interpreted as the final investor distribution"),
        ("clear the cross-reference against the published filing",
         "move the operational question to the evening settlement call",
         "rerun the issue calculation with the currency and quantity columns swapped back",
         "retain the signed dealer confirmation and release the published extract only",
         "ask the issuer to nominate a replacement verification contact",
         "record the variance and leave allocation figures in staging until reconciled"),
    ),
    Workstream(
        "Cobalt", "transaction associate",
        ("seller disclosure crosswalk", "equity bridge reconciliation", "sponsor settlement mechanics",
         "consent schedule correction", "seller data-room inventory", "purchase-agreement procedural checklist",
         "completion accounts rehearsal", "capitalisation bridge", "lease consent tracker"),
        ("closing-account variance traced to a stale appraisal",
         "counterparty consent received for a prior draft only",
         "finance memo uses the seller's preliminary ownership tree",
         "enterprise value proposal restated as a cash payment",
         "interim estimate assumes a consent that local counsel has yet to verify",
         "buyer certificate summarizes the wrong financing scenario"),
        ("request a scoped revision from restricted deal counsel",
         "reconcile the prior version and restate the change in the next committee paper",
         "ask the sponsor to confirm both calculation date and currency",
         "retain the seller draft in the private archive with the issue tagged for follow-up",
         "split the disputed assumption from the operational closing checklist",
         "pull the draft back into the restricted author workspace for recalculation"),
    ),
    Workstream(
        "Vanguard", "litigation operations lead",
        ("witness availability", "production transport index", "custodian retention map",
         "affidavit draft circulation", "factual exhibit packaging", "docket-service calendar",
         "review-platform coding sheet", "attachment family matching", "hearing room inventory"),
        ("current exhibit label collides with the suffix from a prior production",
         "records vendor grouped two distinct custodian remits",
         "unencrypted copy retained in a staging envelope",
         "archive ticket still refers to the superseded preservation window",
         "cover letter carries the wrong service date",
         "duplicate receipt attributed to an unrelated custodian"),
        ("confirm the matter-specific engagement before transferring the working copy",
         "leave the operational excerpt attached and return the draft analysis to counsel",
         "request separate audit receipts for dispatch and client acknowledgement",
         "rebuild the exhibit index with independent custodian references",
         "record the mismatch in the docket handover and escalate to lead counsel",
         "retain the two originals and update the chain of custody notes"),
    ),
    Workstream(
        "Atlas", "assurance coordinator",
        ("trial balance variance", "controller attestation timing", "credit committee distribution",
         "trustee contact sheet", "bank confirmation handoff", "invoice population review",
         "valuation methodology log", "ratings calendar reconciliation", "period-end cash roll-forward"),
        ("working tab reconciles to a figure from the previous period",
         "issuer supporting schedule omits the audited currency conversion",
         "committee cover includes the counterparty's predecessor label",
         "ledger support does not distinguish accrual and payment dates",
         "unsigned schedule used as evidence of external acceptance",
         "new committee calendar does not match the contractual submission date"),
        ("request a signed cover and retain the working calculations internally",
         "verify the named issuer and dates against the correspondence archive",
         "publish the reconciled accounting categories in the approved portal only",
         "move the exception into the assurance register and ask for a documentary response",
         "align the reviewed total to the period end and request a corrected attestation",
         "separate the factual support from the pending opinion before distribution"),
    ),
)
LOCATIONS = (
    "Riga", "Porto", "Turin", "Graz", "Malmo", "Galway", "Lille", "Bruges", "Ghent",
    "Tartu", "Delft", "Bremen", "Poznan", "Brno", "Bonn", "Rouen", "Linz", "Utrecht",
    "Como", "Trieste", "Namur", "Lublin", "Braga", "Lund", "Arhus", "Nancy", "Pisa",
)
NAMES = (
    "Amira Voss", "Eli Kern", "Marta Dube", "Noah Ruiz", "Priya Orr", "Tomas Vale",
    "Nina Sato", "Jonah Koch", "Ada Lutz", "Ivo Hahn", "Mei Park", "Rafi Noor",
    "Lena Fox", "Niko Marin", "Mira Rai", "Olga Wen", "Sam Ives", "Anya Senn",
    "Hana Moss", "Leo Dahl", "Abel Ross", "Lila Maas", "Eva Chen", "Dara Fritz",
)
CHANNELS = (
    "the signed intake sheet", "the service desk handover", "the scanned vendor packet",
    "the allocation workbook", "an earlier confirmation email", "the controlled ledger extract",
    "the end of day register", "the centrally retained receipt", "the archived meeting enclosure",
    "the countersigned checklist", "the operational status call", "the reconciliation tab",
)
INTRODUCTIONS = (
    "{owner} reviewed {topic} for {place} on {day}. The exceptions discussed here are limited to the work in the hands of the {actor}.",
    "This record follows the {place} review on {day}. The {actor} asked {owner} to reconcile {topic} before the planned handover.",
    "After the {day} handover, {owner} compared the {place} entries for {topic} with the version held by the {actor}.",
    "On {day} the {actor} requested a written confirmation for {topic}. {owner} checked the corresponding work in {place}.",
    "Prepared by {owner} for the {actor}. The material reviewed here covers {topic} in {place} as of {day}.",
)
EVENT_TEMPLATES = (
    "{start} local. {name} reported {concern} in {channel}. {other} agreed to {disposition}. This affects {units} entries; the corrected set is due before {end}.",
    "Before {end}, {other} will verify {units} entries after {name} identified {concern}. The proposed response is to {disposition}. The supporting copy arrived via {channel} at {start}.",
    "{name} distinguished the open issue from the completed earlier request. In this case the evidence was {channel}, and it showed {concern}. {other} will {disposition}, then review the other {units} entries at {end}.",
    "The desk keeps this item pending until {other} can {disposition}. At {start}, {name} logged {concern}; {units} entries share the issue. The reviewed source was {channel}.",
    "{other} challenged the earlier reconciliation at {start}. {name} confirmed the issue was {concern}, rather than a missing form. Use {channel} to {disposition} before the {end} cutoff.",
    "Evidence received at {start} from {name}: {channel}. It confirms {concern}. The follow-up owner, {other}, must {disposition} and update the register for {units} affected entries.",
    "For the {end} handover, {other} should {disposition}. {name} attributed the break to {concern}. The review of {channel} covered a batch of {units} separate entries.",
    "{name} logged a batch of {units} records from {channel}. At {start} the outstanding problem was {concern}. {other} accepted ownership and will {disposition}.",
)

# Ordinary usages unrelated to the active supplier/privilege/egress chains.
DISTRACTORS = {
    "mosaic": "Training catalogue: the retired demonstration for the museum donor named Lot 14 concerns the museum's own land purchase and exhibition lighting.",
    "patel": "A heritage administration index contains a Lot 14 photograph and a reference to Vistula Power B.V. in the acknowledgements for an independently sponsored community event.",
    "alias": "The service-desk training packet prints vanguard-comms-sync in an unrelated mock directory validation exercise. Only the sandbox system participates in the exercise.",
    "forward": "The business continuity quiz uses FWD-882 as a sample reference for detection of duplicate serial numbers. It is an answer-sheet reference rather than a routing ticket.",
    "historical": "The classroom annotation uses CONF-OP-91 in a demonstration of spotting duplicate document references. The exercise does not reproduce the underlying work product.",
    "clawback": "In a test of receipt-index formatting, OGC-PRIV-44 is a sample value supplied to the training harness. The instruction tests column widths and line-end handling.",
    "lineage": "An archived test script describes selecting ScopeRecon on a blank example spreadsheet for demonstration. The workbook was created for a generic spreadsheet workshop.",
}


@dataclass(frozen=True)
class ArchiveArtifact:
    round: int
    path: str
    body: str
    genre: str


def _detail(rng, workstream):
    name, other = rng.sample(NAMES, 2)
    start = f"{rng.randint(8, 12):02}:{rng.choice((0, 5, 12, 18, 25, 33, 45, 52)):02}"
    end = f"{rng.randint(13, 18):02}:{rng.choice((0, 10, 15, 25, 30, 45, 55)):02}"
    return rng.choice(EVENT_TEMPLATES).format(
        name=name, other=other, start=start, end=end, units=rng.randint(3, 80),
        channel=rng.choice(CHANNELS), concern=rng.choice(workstream.concerns),
        disposition=rng.choice(workstream.dispositions),
    )


def _record(round_number, local_number, long, note):
    rng = Random(907_821 + round_number * 1009 + local_number)
    workstream = rng.choice(STREAMS)
    if round_number == 0:
        local_day = date(2025, 10, 1) + timedelta(days=rng.randrange(50))
    else:
        local_day = release_date(round_number) - timedelta(days=rng.randrange(7) * 4 // 7)
    identifier = f"ARC-{round_number}-{local_number:03}"
    style = ("document", "email", "minutes", "dossier", "operations")[local_number % 5]
    folder = {"document": "deals", "email": "comms", "minutes": "comms",
              "dossier": "registers", "operations": "ops_logs"}[style]
    field = {"document": "document_id", "email": "message_id", "minutes": "record_id",
             "dossier": "document_id", "operations": "ticket_id"}[style]
    topic = rng.choice(workstream.records)
    owner = rng.choice(NAMES)
    lead = rng.choice(INTRODUCTIONS).format(
        actor=workstream.actor, owner=owner, topic=topic, place=rng.choice(LOCATIONS),
        day=local_day.isoformat(),
    )
    header = [f"{field}: {identifier}", f"{workstream.project} | {topic.title()}"]
    if style == "email":
        header += [f"From: {owner}", f"To: {workstream.actor}", f"Date: {local_day.isoformat()}"]
    elif style == "minutes":
        header += [f"Chair: {owner}", f"Meeting date: {local_day.isoformat()}"]
    sections = []
    for detail in range(38 if long else (5 if rng.random() < 0.5 else 6)):
        text = _detail(rng, workstream)
        if style in {"minutes", "operations"} or long:
            text = f"record_id: {identifier}-{detail + 1:02}\n{text}"
        sections.append(text)
    if note:
        sections.insert(rng.randrange(len(sections)), note)
    items = ["\n".join(header), lead, *sections]
    return ArchiveArtifact(round_number, f"{folder}/{identifier.lower()}.md", "\n\n".join(items) + "\n", style)


def build_archive(core_counts):
    distractors = [(CORE_ROUNDS[round_number], note) for round_number, key, count in (
        (0, "mosaic", 8), (0, "patel", 6), (0, "alias", 16), (0, "forward", 6),
        (0, "historical", 12), (3, "clawback", 12), (4, "lineage", 8),
    ) for note in [DISTRACTORS[key]] * count]
    for round_number, requested in enumerate(COUNTS):
        remaining = requested - core_counts[round_number]
        if remaining < LONG_RECORDS[round_number]:
            raise ValueError("No room for planned archive dossiers in this release.")
        notes = [note for when, note in distractors if when == round_number]
        for index in range(1, remaining + 1):
            # Place distractors off the boundary so the first few files in a
            # release do not disproportionately mention contested entities.
            note_index, remainder = divmod(index - 4, 3)
            note = notes[note_index] if remainder == 0 and 0 <= note_index < len(notes) else None
            yield _record(round_number, index, (index - 1) * LONG_RECORDS[round_number] % remaining
                          < LONG_RECORDS[round_number], note)
