"""Background portfolios tied to fixed public procurement observations.

Reference amounts and filing metadata are original observations. Documents
only identify a relationship to an observed award when its record is named.
Live Helios prices and prior operating files are exercise transactions.
"""
import csv
from datetime import date, timedelta
import io
from random import Random

from .exhibits import BILL, CONTRACT, CRM, MAIL, TEAM, TECH

PLANTS = ("Conveyor exchange", "Cold-start test", "Boiler blend", "Kiln historian",
          "Tunnel relay", "Bearing diagnosis", "Water chem loop", "Remote substation",
          "Field vault", "Pack line intake", "Turbine inspection", "Line purge",
          "Dryer rollback", "Gate customs", "Battery staging", "Nitrogen monitor",
          "Pallet trace", "Hydraulic press", "Thermal cabinet", "Ice plant")
STAFF = ("Orla Benton", "Lena Volpe", "Jonas Okafor", "Evan Sund", "Inez Bell",
         "Nikhil Mehra", "Iris Mora", "Peter Lennox", "Noel Reese", "Eric Daoud")
ROLES = ("procurement", "operations", "commissioning", "controller", "logistics",
         "field assurance", "tenant reliability", "buyer finance")
PRACTICES = (
("commercial qualification", "Look for purchases in equipment and support lots under a single buyer, and trace renewal rights by delivery segment. Unit economics should come from verifiable units. Several broad award records combine a platform, implementation and maintenance, making their dollar amounts comparable only at the whole award level."),
("receipt sequencing", "Check the timestamp at which the transaction was received against the dates on downstream attachments. The controller's staging workbook can predate the bank remittance. Some lines remain provisionally recognized pending the tested activation date. The team keeps payment batches separate from accepted order books."),
("deployment boundary", "Plant management keeps a written register of the equipment points cleared for active use and the sites still relying on emulation. The firmware printout can say a feature is available while the installed mode prohibits it. A compatible feature in the current certificate does not make the contractual operating date earlier."),
("record transfer", "Document control assembled the working copy from materials supplied by both the distributor and the beneficial user. A spot check of commercial contact details should be done using the original receiver stamp. Resource forecasts describe handling effort and are not authorized customer commitments."),
("volume term arithmetic", "Seasonal price tiers are a function of units ordered at signing. A price forecast for expansion uses the same unit list throughout the forecast. The indicative option shell remains separate so the order can be priced and audited without assumptions about the use of future options."),
("renewal and credit", "Training credits roll off on anniversary when unused. Controller should verify actual entitlements by the serial range and beneficiary. Quote revisions can allocate total consideration by products, while the recognition book relies on the dated obligation schedule and its approvals."),
("integration risk", "Engineering removed unsupported simulations from the acceptance evidence and retained the initial assertions. The recovery plan has a factory image, an installation record and a site-ready marker. An unsigned commissioning sheet therefore does not move a delivery date for an executed promise."),
("independent comparables", "Market operations validates the date, procurement vehicle and business unit before adding an observed award to a price bracket. They preserve original award description and the cited version in the comparison register. Do not infer an individual supplier's confidential floor from a public program-level amount."),
("exception release", "A deviation may remain open even where a purchase is commercially attractive. Check whether the actionable record is the priced statement, an amendment or an acknowledgement by the receiving authority. The inherited worksheet includes old configurations kept only to reconcile prior day movements."),
("maintenance handback", "Operations left the site available for its scheduled overnight split shift. Facilities could move spare controllers after the transition if they retained a record of custody and put unused versions in the closed file. The provisioner verified replacement devices by serial range only after the final acceptance."),
("inventory cut", "The warehouse extract uses shipped quantities, so the actual installed keys also need to be checked. Duplicate serials during a return can remain in two distributions for one day. System reconciliations tag that movement separately and retain gross and net quantities for the following morning."),
("security signoff", "Historical plans in accounts sometimes omit the plant manager's physical-security requirements. Whitepapers list product features by platform family. Before using them for a sizing or suitability claim, match the licensed edition, boot profile and supported site topology to the authenticated client requirements."),
("contract revision", "The approval path records which counterparty signed the order and which signed a nonbinding letter of intent. Previously forecast prices remain for trend visibility. Review should trace the operative signed release even when a draft uses the latest file modification date."),
("schedule administration", "Receipt of an order is distinct from recognition of a delivery. Staff continue to hold open the shipping calendar even for a credit-approved buyer. If a quarter closes before a deferred site is made available, the delivery checkpoint carries forward with the recorded commitment."),
("evidence handoff", "The escalation file links warehouse labels, bank references, installation intake and legal approvals. Each custodian attests only facts in the system they control. Material alteration should be documented in an approved later release with a reference to the original, which remains readable."),
("capacity planning", "The schedule includes support for customer calls and internal research. For high-dependency diligence the named approver needs a free same-day capacity. The regional deadline refers to the revised order being in hand, so a booked time after close belongs to the next opportunity window."),
("catalog scope", "The advertised platform group covers trial subscriptions, telemetry support and production key bundles. Some buyers choose only a limited portion at point of sale. The order editor should confirm cutover and reservation intervals before adding a comparison to the underlying signed cohort."),
("historical exception", "A resold order in the older queue was reopened for address validation, then approved when the buyer produced the final institution entry. It is useful as a contrast for matching names across systems. Absence of a domain on the first page usually means checking the activation sheet rather than assuming free eligibility."),
)

DESKS = {
    CRM: ("Revision book", "Price-volume ladder", "Deal desk intake detail", "Sales stage history"),
    CONTRACT: ("Channel exhibit", "Commercial term sheet", "Delivery schedule", "Signature index"),
    TEAM: ("Capacity close", "Negotiation callback", "Workload note", "Operations retrospective"),
    TECH: ("Interoperability run", "Deployment worksheet", "Lab attendance", "Commissioning memo"),
    BILL: ("Provisioning export", "Settlement batch", "Payment application", "Logistics ticket"),
    MAIL: ("Customer thread", "Controller attachment", "Buy-side escalation", "Approval trace"),
}


def source_document(row):
    return (f"USAspending.gov reported award observation. Reference `{row['generated_internal_id']}`. "
            f"Recipient: {row['Recipient Name']}. Agency: {row['Awarding Agency']} / {row['Awarding Sub Agency']}. "
            f"Type: {row['Contract Award Type']}. Award amount: USD {row['Award Amount']:,.2f}. "
            f"Reported start: {row['Start Date']}. Reported end: {row['End Date']}."
            f"\n\nPublic award description: {row['Description'] or '(field empty)'}\n\n"
            f"Source: https://www.usaspending.gov/award/{row['generated_internal_id']}\n\n"
            "Amounts represent the reported award observation. These are not a Helios or RivalTech offer "
            "and do not resolve a buyer's approval, pricing floor, ordered units or a simulated receipt.")


def background(index, area, awards, size="standard"):
    rng = Random(62_501 + index)
    source = awards[index % len(awards)]
    facility = rng.choice(PLANTS)
    file_no = f"HX-{index * 7 + 21:05d}"
    owner, collector = rng.sample(STAFF, 2)
    group, project = rng.choice(ROLES), rng.choice(PLANTS)
    doc_date = date(2024, 1, 1) + timedelta(days=rng.randrange(638))
    nearest = awards[(index * 43 + 11) % len(awards)]
    amount = int(abs(source["Award Amount"]) * rng.uniform(.45, 1.10) / 1_000) * 1_000
    term = rng.choice((90, 180, 365, 540, 730))
    seats = rng.randrange(24, 880)
    title = f"{rng.choice(DESKS[area])} | {facility} | {doc_date:%Y-%m}"
    header = (
        f"{doc_date.isoformat()} | {owner} to {collector}, {group} | Closed reference {file_no}\n\n"
        f"The {facility.lower()} portfolio records {seats:,} operational units at {term} scheduled "
        f"days. Plan value USD {amount:,} in the closed exercise ledger. {project} kept its "
        f"separate approval account. For range checking {owner.split()[0]} compared the "
        f"observed federal award {source['Award ID']} with award {nearest['Award ID']} and "
        "left the classification in the quarter archive. These observed awards are public reference points "
        "for size and scope; the file covers an internal exercise project and carries no current approval.\n"
    )
    text = [header]
    picks = {"short": 2, "standard": 5, "long": 10, "extended": 17}[size]
    for pos, (subject, paragraph) in enumerate(rng.sample(PRACTICES, picks), 1):
        activity = rng.choice(PLANTS)
        custodian = rng.choice(STAFF)
        wait = rng.randrange(1, 37)
        effective = (doc_date + timedelta(days=wait)).isoformat()
        delta = rng.randrange(-120, 218)
        text.append(f"\n## {subject.capitalize()} · {file_no}/{pos}\n\n"
                    f"{activity} records {delta:+d} units for review by {custodian} on {effective}. "
                    f"{paragraph}\n")
    return title, "".join(text)


def sheet(index, area, awards, large=False):
    rng = Random(135_931 + index)
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["exercise_ref", "custody", "assigned_site", "unit_count", "book_value_usd",
                     "analogue_award_id", "observed_award_amount_usd", "record_state"])
    for row_no in range(28 if large else 12):
        sample = awards[(index * 31 + row_no * 37) % len(awards)]
        num = rng.randrange(16, 301)
        value = int(sample["Award Amount"] / rng.randrange(25, 190) / 100) * 100
        writer.writerow([f"HX-{index:04d}/{row_no:02d}", rng.choice(STAFF), rng.choice(PLANTS), num, value,
                         sample["Award ID"], sample["Award Amount"], rng.choice(
                             ("signed", "void", "draft", "reconciled", "superseded"))])
    return out.getvalue()


def contract_register(index, awards, *, long=False):
    """Dated comparison and invoice details for inactive neighbouring accounts."""
    rng = Random(44_907 + index)
    fields = ["\n## Archived order movements", "",
              "Ledger reference | Operation | Product lane | Prior budget USD | New authority USD | Federal comparison"]
    for seq in range(38 if long else 8):
        row = awards[(index * 41 + seq * 13) % len(awards)]
        qty = rng.randrange(11, 125)
        amount = qty * rng.randrange(250, 3500)
        fields.append(f"TX-{index:05d}/{seq+1:02d} | {rng.choice(('provisioned','reversed','queued','accepted','forecast'))} "
                      f"| {rng.choice(PLANTS)} | {amount:,} | {amount + rng.randrange(-20000,90000):,} "
                      f"| {row['Award ID']} ({row['Award Amount']:,.2f})")
    return "\n".join(fields) + "\n"
