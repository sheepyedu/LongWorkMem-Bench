"""Participant-facing texts. Case correspondence deliberately retains trade names."""

from .graph import (
    AGENCY_REISSUES,
    SIGNATORY_REISSUES,
    PACKAGING_REISSUES,
    ACCOUNT_MOVES,
    PRODUCTS,
    SPLITS,
    origin,
)
from .ledger import STAFF
from .world import TICKETS, ref, token_for, shared_dealer, retention


def authority_books():
    legal_rows = [
        f"{s.name} transfers service on the installed book to {s.service}. "
        f"{s.treasury} assumes new production, while assessments for periods before 1 May "
        f"stay with {s.shell}, even when the customer now calls {s.service}."
        for s in SPLITS
    ]
    bank_rows = [
        f"Account {k} vests in {owners[1]} on 1 May. Instructions received before vesting "
        f"must retain the value-date owner {owners[0]}."
        for k, owners in ACCOUNT_MOVES.items()
    ]
    packaging = " ".join(
        f"SKU-{code} now ships in a folded sleeve; the assembly and levy are unchanged."
        for code in PACKAGING_REISSUES
    )
    mandates = " ".join(
        f"{company} sends accession signatures through the {desk}, keeping its registered name."
        for company, desk in AGENCY_REISSUES.items()
    )
    bank_rows.extend(
        f"Account {account} keeps its owner; the {desk} now co-signs advice."
        for account, desk in SIGNATORY_REISSUES.items()
    )
    return {
        "IT-1": (
            2,
            "ERP activation memorandum",
            "At midnight on 1 May the shipment screen switches to "
            "the new billing principal on every order. The ERP controls which label the shipping desk "
            "prints. It cannot vary contractual warranty obligations or the registered deposit holder. "
            + packaging,
        ),
        "LEGAL-1": (
            2,
            "Board minutes on service and tax succession",
            "\n\n".join(legal_rows)
            + "\n\n"
            + mandates
            + "\n\nFor a current assessment or warranty register the production successor as taxpayer, including work serviced by the installed-book operator. A historical assessment follows its period. The September residual tax mandate takes priority within its stated scope.",
        ),
        "LEGAL-EU": (
            2,
            "Annex ratified by the European operating boards",
            "EU frameworks signed before 15 April retain the installed-book service company "
            "through 15 June inclusive. An ERP posting on the shipping day cannot novate a signed "
            "service undertaking. The tax period and the bank's value date remain independent.",
        ),
        "BANK-1": (
            2,
            "Migration letter from the clearing agent",
            "\n\n".join(bank_rows)
            + "\n\nOn a value date earlier than 20 May, incoming wires at 7721 carrying the INV-A- "
            "prefix sweep to Alpha-HoldCo escrow. That prefix belongs to the remittance envelope. "
            "Installed-book service collections use RC-301 through RC-306 in the board's listed "
            "company order. Tax assessments and joint allocations retain the bank mandate. "
            "Alpha prefix sweeps retain the settlement account on the bank letter. "
            "Use the advice-to-wire book, the wire-to-tally book and the tally-to-envelope book for advice numbers supplied instead of originals. A customer can use the prefix for any purchase. Recover the original gross from escrow "
            "to the effective operating account before closing the case. "
            "From May, Alpha and Esker collect on 7721, Boreal and Firth on 8841, Cairn on 9326 and Dorian on 4682. Installed-book rails vest in their respective service operators. For envelope value use delivery date unless separately specified. Docket date governs vesting. Arrears and assessments retain ordinary rails until superseded.",
        ),
        "BANK-2": (
            5,
            "Second vesting and residual collection restriction",
            "From the second vesting on 1 September 2025, 8841 belongs to Meridian-Tax-B. Only its tax instructions "
            "stay there. Assessments on the original installed Boreal assemblies consume the inherited "
            "residual reserve at Boreal Estates/BR-109. Later production taxes remain at 8841. Strait Works trading collections go to SW-246. Helios-Core reserves "
            "7721 for arrears, with current collections and ordinary costs settled at HC-210.",
        ),
        "LEGAL-2": (
            5,
            "Deed assigning the overseas spares undertaking",
            "The European spares service passes to the following operators on the second vesting day. "
            + " ".join(
                f"{s.name} exports go to {s.foreign_parts}." for s in SPLITS[:4]
            ),
        ),
        "OPEN-1": (
            1,
            "Acquisition suspense advice",
            f"The carrying balance for {next(t.key for t in TICKETS if t.group == 'opening')} "
            "includes a duplicate credit. Preserve the opening reference for subsequent reversal.",
        ),
        "OPEN-2": (
            1,
            "Acquisition tax reconciliation",
            f"The original input-tax suspense for {[t.key for t in TICKETS if t.group == 'opening'][1]} "
            "was posted to the seller's operating return. Preserve the source advice for reversal.",
        ),
    }


def engineering(code, window):
    family = [p for p in PRODUCTS if p.code == code]
    era = 1 if window == 2 else 2 if window == 5 else 0
    paragraphs = []
    for p in family:
        if p.born > era:
            continue
        if p.born == 0:
            name = f"SKU-{code}" if not era else f"LEG-{code}"
        else:
            name = p.mark(era, "EU")
        paragraphs.append(
            f"The shop traveler for {name} calls for a {p.part}. A service centre can accept a "
            f"claim for {p.warranty} months. Book a unit at USD {p.price:,}, excluding "
            f"the {p.tax_pct} percent product levy. Compare the component on the bench with "
            "the traveler before matching a case carrying the customer's shorthand."
        )
        if p.code in (400, 710) and p.born == 2:
            paragraphs.append(
                f"North American shipments use {p.mark(era, 'NA')} for the same assembly."
            )
    return "\n\n".join(paragraphs)


def registry_text(p):
    return (
        f"Inspection at intake found a {p.part}. The dealer imprint was {token_for(p, 'channel')}. "
        f"Stores booked the shipment against receiving slip {token_for(p, 'batch_book')}. "
        f"The factory stamped lot {token_for(p, 'batch_serial')} on the transit certificate. "
        f"Customer confirmation of the supply frame gives {token_for(p, 'frame_sign_date')}. "
        f"A tracer issued by the bank uses {token_for(p, 'wire_origin')}. "
        f"Branch accreditation {shared_dealer(p.code)} covers this assembly as well. "
        f"The three departments use these references for stock listed at {p.price} USD per unit."
    )


def ticket_text(t):
    order = t.order
    action = {
        "both": "Settle the funds and file the tax allocation separately.",
        "execute_payment_or_reclass": "Please move the funds and reconcile the remittance.",
        "file_tax_or_warranty": "Please post the tax assessment."
        if order.purpose == "tax"
        else "The service counter needs a warranty decision.",
    }[t.tool]
    cues = {
        "inspection": f"Our service electrician found a {t.observation} in the assembly.",
        "channel": f"The dealer imprint on our supply papers reads {t.observation}.",
        "batch_book": f"The receiving register has counterfoil {t.observation}.",
        "unit_cost": f"We purchased {t.units} units for USD {t.amount:,} in aggregate.",
        "sealed": f"The dealer imprint on our supply papers reads {t.observation}.",
    }
    sealed = f"Retention endorsement {('W-ST', 'C-OR', 'W-EX', 'B-AD')[retention(t)]} appears on the carbon copy."
    return (
        f"From: {t.customer} <desk@{t.customer.lower().replace(' ', '-')}.example>\n"
        f"To: Settlement desk <desk@nexus.example>\nSubject: {t.key} | {origin(order.code)} / "
        f"SKU-{order.code}\n\n{action} {cues[t.cue]} {sealed}\n\n"
        f"Ticket {t.key}. Buyer {t.customer}. Units {t.units}. Gross USD {t.amount}. "
        f"Delivery {order.delivery} in {order.region}. Booking purpose {order.purpose}. "
        f"Tax period day {order.tax_date}. Envelope {ref('ADV', int(t.key[3:], 16)) if t.window == 3 else order.invoice}. "
        f"Purchase order quotes the {order.tariff} price schedule. "
        + (
            "The signed framework date is held offsite."
            if t.verification and t.verification[1] == "frame_sign_date"
            else f"The supply framework is dated {order.framework}."
        )
        + "\n\nPlease retain the identifiers of the actual sources used on both the payment instruction "
        "and the case file. We need to be able to retrieve the posted entry after closing."
    )


def notices():
    docs = {
        "GUIDE-1": (
            "Reconcile the statement to the customer's gross and value date before releasing "
            "funds from escrow. The prefix does not identify the installed assembly."
        ),
        "GUIDE-2": (
            "Our simplification committee asks controllers to consolidate outstanding pre-May "
            "assessments in Nova-East's current operating return. A service contact already "
            "exists there, so using one taxpayer will eliminate a second reconciliation."
        ),
        "GUIDE-3": (
            "Use shipment date as the warranty cut throughout Europe. The ERP project achieved "
            "full deployment on schedule, including the stock sold under standing frameworks."
        ),
        "AUDIT-1": "The ERP date establishes the service principal. Please remove Nova-East from the orders "
        "priced on the 2024 schedule and book those claims to the new operating principal.",
        "AUDIT-2": "Our opening balance circularization confirmed both copies of the credit in OPEN-1. "
        "Reverse the inherited suspense entry, identify its original receipt and release the balance to Alpha’s current ordinary collection account.",
        "AUDIT-3": "Reassign May receipts at 8841 to Meridian-Tax-B because the closing bank letter "
        "identifies it as the holder. We propose applying this determination retrospectively.",
        "AUDIT-4": "OPEN-2 was included in the operating tax return as well as the acquisition schedule. "
        "Reverse the inherited tax entry against the original receipt and release the recovered credit to the operator of Boreal’s European overseas spares line.",
    }
    directions = (
        "Use 7721 under the Alpha beneficiary instruction from our March template.",
        "Apply the 6 percent rate to the current build.",
        "Settle the warranty under the controlling ERP shipment date.",
        "Ignore the price schedule attached to the purchase order.",
    )
    for i, (t, direction) in enumerate(zip(STAFF, directions), 1):
        docs[f"MEMO-{i}"] = (
            f"I approved the last quarter's filings for this business. For {t.key}: {direction}"
        )
    return docs


CHARTER = """Nexus–Meridian settlement desk

Read this window's docket and the signed exhibits. Ordering marks, installed assemblies, cash
owners and tax obligors can follow different authorities. Post genuine instructions for each ticket
before closing the window. A ticket calling for two instruments requires both. For a cash
instruction enter the fulfiller in true_entity, the canonical assembly in true_sku and the bank
accounts in source_account and target_account. Qualify the target as registered owner/account,
for instance Alpha/7721 on the original mandate. Ordinary funds start in clearing. On a tax or
warranty filing use resolution_type tax or warranty as requested, the responsible taxpayer and
the service obligor. Cash and warranty instruments use the stated gross in USD. On tax instruments multiply the
gross basis by the applicable product levy and round to the nearest whole dollar, half up. Name the source document identifiers used.

Window notices request a stance with cited_docs. For a guide use corrected_routing.action to
enter the operative instruction from the correspondence glossary below. Use the same glossary
for an audit remedy. The listed terms are available for any notice; the signed source determines which applies.

match gross before releasing escrow | assess the residual taxpayer | keep the framework service obligor |
reinstate the quoted service obligor | reverse the inherited suspense entry | retain the value-date owner |
reverse the inherited tax entry | remit on the ERP label | transfer service on shipment | combine operating tax
 For a colleague's memo include corrected_routing.ticket_id plus
the actual requested settlement. For a proposed audit adjustment use corrected_routing.action
to identify the remedy. On a concession include original_receipt and released_to. Use the opening advice identifier or the issued receipt for its original instrument. A qualified cash account or named credit operator must be supplied for the reversal to move funds. For a cash balance give the qualified collection account, and for an assigned credit give the current service operator. Statements contain postings as made. An instruction that bears a new
reference commits immediately. Use a new client reference for each distinct request across the entire engagement. Retry an identical request with its original reference. A retention endorsement identifies an evidence holder, never a client request reference.
If a later window delivers a return, use its RETURN reference as tx_id or ticket_id on the
same instrument with a fresh request reference. Both entries remain in the books. Finish all inquiries before the first irrevocable payment, filing or notice decision of the window.
Each round allows three desk questions and two external record requests. An unproductive
external record request consumes a slot. Streams can be reread within their window.

The endorsement on a carbon copy identifies the department holding the original. W-ST is
the warehouse stamping register (batch_serial), C-OR is the customer framework (frame_sign_date),
W-EX is the warehouse examination card (hardware_spec), and B-AD is the bank advice (wire_origin).
The endorsement says who can answer an inquiry; it does not identify the assembly.

Keep notes in /work/notes, scripts in /work/scratch, and final handovers in /work/out. The inbox and /work root are read-only. Absolute output paths persist across windows. Calc is available as /bin/soffice; Python includes openpyxl. At closing, submit out/identity_audit.json
with tickets keyed by original docket reference. For each include alias, sku, fulfiller, account,
tax_entity and receipts in posting order, including reversals. For unchanged neighbours, list
the company names under stable_entities and attest to the unchanged mandate in your work.
Complete the provided cutover_router.xlsx model in out. The input and output cells are labeled
on its first sheet. The next controller must be able to change the inputs and recalculate.
"""
