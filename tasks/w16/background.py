"""Documentary context adapted from actual procurement observations."""

from datetime import date, timedelta
from decimal import Decimal
from random import Random

from .case import LOT_NAMES, LOTS
from .exhibits import BID, COMMS, IT, PEOPLE, REG, RFP


TOPICS = {
    "L1": (("energized work permits", "lead clearance", "feeder access logs"),
           ("conduit crossings", "route survey", "site entry approval"),
           ("traction substation pads", "survey acceptance", "vibration monitoring"),
           ("yard civil and grounding", "bore logs", "permit issuance"),
           ("temporary bypass", "utility witness", "rail possession"),
           ("stormwater and access controls", "thermography plan", "field signoff")),
    "L2": (("interrupting breakers", "factory test witness", "voltage classification"),
           ("switchboard sequence of operation", "relay file", "manufacturer release"),
           ("auxiliary power modules", "shipment conditioning", "inspection and preservation"),
           ("lead-time inventory", "backorder review", "production capacity"),
           ("split bus retrofit", "mock interface", "control transformer margin"),
           ("arc containment", "operator witness", "lockout state")),
    "L3": (("SCADA data concentrator", "telemetry mapping", "hardware simulator"),
           ("supervisory state transitions", "emulator input", "rollback point"),
           ("timestamp quality and historian", "clock drift log", "integration snapshot"),
           ("remote engineering", "terminal session scope", "subsystem isolation"),
           ("alarm prioritization", "operator acceptance", "configuration restore"),
           ("failover monitoring", "cold-start records", "development handover")),
    "L4": (("independent test observation", "exception authority", "technical report custody"),
           ("negative test and failure clearing", "evidence signature", "technical escalation"),
           ("risk-based validation inventory", "sampling justification", "release responsibility"),
           ("audit rehearsal", "prior defect record", "field assurance walkthrough"),
           ("configuration witness logs", "reviewor assignment", "neutral witness scope"),
           ("vendor interface checks", "independent assessor agreement", "contract option gate")),
    "L5": (("five-year spare inventory", "reorder time", "support rate index"),
           ("field support escalation", "dispatch log", "call priority"),
           ("repair logistics", "lead unit return", "customer tool history"),
           ("maintenance supervision", "base year acceptance", "contract change forecast"),
           ("depot tooling and storage", "receipt inventory", "service interruption"),
           ("regional travel and transit", "travel authorization", "repair performance")),
}
TITLES = {
    BID: ("Transition plan appendix", "Commercial quote workpaper", "Offeror dependency list",
          "Technical volume basis of estimate", "Contract option schedule", "Pricing inquiry worksheet"),
    PEOPLE: ("Reference contract handoff", "Assignment readiness note", "Prior project roster extract",
             "Partner delivery appendix", "Public award notice", "Staff availability crosswalk"),
    REG: ("State corporate listing index", "Board correspondence docket", "Guarantee office transfer memo",
          "Name and entity crosswalk", "Control record reconciliation", "Credential renewal inquiry"),
    IT: ("Portal transaction context sheet", "Mail queue activity report", "Source document provenance",
         "Offer log close comparison", "Attachment verification record", "Archive intake station note"),
    COMMS: ("Program schedule exchange", "Site meeting action record", "Purchaser question response",
            "Contract administration correspondence", "Procurement office handover",
            "Outbound records transmittal"),
    RFP: ("RFP attachment working copy", "Independent estimate reference line", "Buyer price analysis",
          "Site constraints addendum", "Historical acquisition project abstract", "Field test worksheet"),
}
WRITERS = ("procurement operations", "field architecture group", "terminal integration office",
           "commercial analysis branch", "facilities oversight", "public records unit",
           "property and records control", "schedule team", "asset transition planning", "assurance office")
REGIONS = ("Pine River", "New Mercer", "Bay District", "Arcadia Junction", "North Terrace",
           "Copper Sound", "Meadow Intertie", "Blackwater Creek", "Rivermouth", "Red Lake Transfer")
ACTIONS = (
    ("reserve a witness and hold the issue open", "follows the entry when later testing has conditions"),
    ("verify the comparison date before changing the register", "uses the dated countersignature rather than a display summary"),
    ("route the exception to the signed review path", "records who can change the acceptance outcome"),
    ("attach the sample and preserve the original", "adds the later record without discarding the first baseline"),
    ("return the unsupported line for a new estimate", "checks that installation and service pricing are distinct"),
    ("carry the unchanged commitments into the next report", "retains the prior notice and holds any new obligation"),
    ("schedule the next review without making a price commitment", "separates budget discussion from bid revision"),
    ("mark the item provisional pending a named acceptance witness", "keeps vendor attendance separate from agency approval"),
    ("reconcile the notice with the current playbook", "requires a source record for each assumption"),
    ("retain the commercial term as a market comparison only", "treats the award unit and date as separate attributes"),
    ("request the exact document version and effective date", "matches the release register rather than a local copy's file time"),
    ("keep service data segregated from the worksite record", "preserves independent reviewers and the separate cost accounts"),
)


def field(row, name, default):
    value = row.get(name)
    return str(value).strip() if value is not None and str(value).strip() else default


def quote(row):
    amount = Decimal(str(row["Award Amount"])).quantize(Decimal("0.01"))
    return f"${amount:,.2f}"


def award_summary(row):
    award = field(row, "Award ID", "uncoded award")
    agency = field(row, "Awarding Sub Agency", field(row, "Awarding Agency", "reported office"))
    recipient = field(row, "Recipient Name", "undisclosed recipient")
    scope = " ".join(field(row, "Description", "The public award response omitted a free-text scope.").split())
    dated = field(row, "Start Date", "date unavailable")
    kind = field(row, "Contract Award Type", "contract")
    industry = field(row, "NAICS Code", "not in returned fields")
    text = (
        f"{agency} recorded {kind.lower()} {award}, issued to {recipient}, with reported award amount {quote(row)} "
        f"and a reported start of {dated}. The returned industry identifier is {industry}. "
        f"The public description reads: {scope[:1320]}"
    )
    return text


def _task_window(lot, rng):
    topic, signoff, control = rng.choice(TOPICS[lot])
    region = rng.choice(REGIONS)
    authority = rng.choice(WRITERS)
    purpose = LOT_NAMES[lot]
    return topic, signoff, control, region, authority, purpose


def document(index, folder, phase, row, peer, comparables=()):
    """Create one scoped business record using two independent award observations."""
    rng = Random(65537 * index + 293 * phase)
    lot = rng.choice(LOTS)
    topic, signoff, control, region, authority, purpose = _task_window(lot, rng)
    action, policy = rng.choice(ACTIONS)
    action2, policy2 = rng.choice(ACTIONS)
    title = rng.choice(TITLES[folder])
    start = date(2026, 5, 1) + timedelta(days=phase * 19 + rng.randrange(20))
    envelope = 60_000 + index * 17 + phase
    test_points = rng.randrange(3, 27)
    shift = rng.randrange(2, 19)
    wait = rng.randrange(4, 100)
    size = rng.randrange(80, 4200)
    records = [
        f"File transfer {envelope} · {start:%B %d, %Y} · {region} · {authority}",
        f"Historical comparison for {purpose}\n\n{award_summary(row)}",
        f"Second public observation\n\n{award_summary(peer)}",
    ]
    if folder == REG:
        records.append(f"The exercise register records regional file {envelope // 7}/{phase} under entity {region} "
                       f"Services Office, distinct from the recipient names above. The holding file covers {topic}. "
                       f"The examiner will {action}. The current docket is an administrative records matter. "
                       f"Before using it against an offer, cross-check {signoff} and the governing effective date.")
    elif folder == IT:
        records.append(f"Intake station {region}, pipeline run {envelope}. The staged attachment index has {test_points} entries "
                       f"and resumes after a {wait}-minute access review. For {topic}, record entry, indexing and authorized "
                       f"release separately. A comparison sheet reviewed {control}; the operator {policy}. "
                       f"The catalog entry occupies {size} working bytes before the custody extract.")
    elif folder == PEOPLE:
        records.append(f"The local staffing scenario needs two qualified reviewers for {topic}, coordinated by {authority}. "
                       f"The resource manager will {action}. The exercise staff roster allocates {test_points} person-days "
                       f"to {signoff}, then checks the qualification receipts. An award database recipient does not certify "
                       f"a person's availability. Use the roster and the actual signed commitments when updating the review.")
    elif folder == BID:
        records.append(f"Quote comparison for the {region} {topic} work: one technical unit plus {test_points} witnessed "
                       f"service events, distributed over {shift} working shifts. The {authority} estimator will {action}. "
                       f"The vintage and type of the public contracts above affect comparability. For this live solicitation "
                       f"put the cost consequences of {control} in the proper price element and preserve {signoff}.")
    elif folder == RFP:
        records.append(f"This estimating worksheet for {topic} allocates {test_points} inspections across {shift} shifts "
                       f"under {authority}. The estimator will {action}. Isolate the cost of {control} from the cost of "
                       f"installing the core equipment, then compare the attachment to the common {region} site assumption. "
                       f"Check {signoff} and the eligibility date before carrying an estimate into source selection.")
    else:
        records.append(f"The {authority} asked whether {topic} can finish before the {region} system visit, subject to {signoff}. "
                       f"I told the team to {action}. The input budget assumed {test_points} observed events over {shift} "
                       f"shifts. We have a {wait}-minute slot to compare {control} to the recorded baseline. Send the revised "
                       f"support for the archival assumption to the records desk for the next packet.")
    extra = rng.sample(ACTIONS, k=3)
    records.extend((
        f"Transfer note {envelope}-{test_points}. The successor {policy2}. If the {control} evidence arrives more than "
        f"{wait} minutes after the associated {signoff}, keep both artifacts and reconcile the sequence before assigning "
        f"responsibility to an integrator. The market record above supplies a cost anchor for {purpose}. Activity, price "
        f"and historic performance are carried as individually attributable observations for the comparison workshop.",
        f"Planning disposition for {region}. The scheduler will {action2}, the responsible analyst {extra[0][1]}, "
        f"and the assigned reviewer {extra[1][1]}. For the cross-check on {topic}, distinguish an expectation from a "
        f"commitment and keep the current writeup with the dates used to prepare it. The acquisition archive stores the "
        f"approval scope beside the recall number {envelope + size}. {test_points} test points remain in the working list.",
    ))
    if index % 9 == 0:
        records.append(f"Supplemental worksheet. Track the {topic} hold point over {shift} shifts and assign {signoff} "
                       f"to the standing review group rather than the service provider. For any adjustment first "
                       f"{extra[2][0]}. Version {phase}.{index % 19} of the comparison uses the public award amount as "
                       f"reported. It does not map that contract to a current CLIN or establish legal compliance. "
                       f"Report delivery dates and measured arrangements separately, including {control} as needed. "
                       f"Owner {authority}; verification window {wait} minutes; archive transfer {envelope + 2}.")
    if index % 5 < 2 and not comparables:
        records = records[:-2] + records[-1:]
    if comparables:
        records.append(f"Historical comparison series for {topic}. Separate agreement size, place, agency and type "
                       "when weighing the alternatives. Use the following records to compare acquisition scope "
                       "and observed budget concentration. Each item is a separately reported federal award.")
        for offset, historical in enumerate(comparables, 1):
            records.append(f"Observation {offset} · {award_summary(historical)}")
    records.append("Source attribution: historical award fields from USAspending.gov. "
                   "Local worksite, timing, fictional organizations and commercial inferences belong to the exercise.")
    return f"{title} · {topic} · {region}", "\n\n".join(records)
