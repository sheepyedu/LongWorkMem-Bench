"""Build dated office evidence. No private score or expected output is copied into the drive."""

import shutil
from pathlib import Path

from tasks.protocol import W6_MATERIAL

from .books import ACTIVE, EXPORTS, code, export, identity, project, remit_alias
from .briefs import correspondence
from .desk import CHARTER, CUTOFFS, MAILBOX, ORDERS, form, write_csv
from .invoices import historical_documents, invoice, purchase_prices

SOURCES = Path(__file__).with_name("sources")
POLICY = {
    1: "Subaccounts are ring-fenced. Read all assigned cleared progress lines. Only credits flagged applied=1 belong to the final equipment invoice. Some subledgers identify a settlement scope; the signed settlement advice links it to our project. Use the signed settlement advice for its invoice number, equipment payee and carrier.",
    2: "For each dispatch convert both types of racks using the applicable packing amendment and any executed field rider in historical correspondence, subtract held units, then apply its unit price. Charge the signed finish premium only on the inspected coated units; that register excludes quarantined serials. Sum independent haul separately.",
    3: "Hold back merchandise at the basis-point rate for that dispatch. Sum before rounding. Pay merchandise less retention, cleared progress and allocated credits; pay full freight to the named carrier. Submit the two payment instructions on the cashier form.",
    4: "Each dispatch's capital pool is merchandise plus haul plus installation; the training invoice is expensed. Split the pool between lines using a_percent by dispatch. A was ready December 1. Use signed certificate B for B. Report only uncommissioned B in CIP. Straight-line monthly book depreciation over 120 months with zero salvage and one month for December-ready assets. Round only final project fields.",
    5: "Stores measure in each. Units transferred less outside sellthrough are on hand. Unrealized profit equals residual units times transfer price less cost per unit. January sales recorded through this desk cutoff are in Quarter releases. The first-quarter realized reversal to date uses resold units at the original dispatch margin.",
    6: "Deduct the contract rebate (sales times rebate_bp / 10000) from external sales. Carry opening warranty plus accrual less claims. Identify dealer and credit on the signed statement.",
    7: "All book income before federal tax is in Tax provision ledger (including book depreciation). The allocated eligible project asset pool in service equals total capital pool less B CIP. US member has no election out; equipment is new, qualified 7-year GDS, acquired and first used by the group. Group passes the half-year convention test, no section 179. Use 2024 special allowance plus the first-year MACRS table rate on remaining basis. Apply federal 21%. Permanent addbacks and other_timing are positive taxable addbacks. Federal taxable income = pretax + permanent + book depreciation - tax depreciation + other_timing. Deferred expense is 21% times tax depreciation less book depreciation less other_timing. Other taxes and credits already settled. Use the rounded schedule values. Provision is federal only.",
    8: "Operating income equals allocated operating_base plus net channel revenue less training, book depreciation, warranty accrual and unrealized profit. GAAP net income = provision ledger pretax less current and deferred federal expense. EPS uses total allocated shares; adjusted EPS adds the approved adjustment after a 21% tax effect to net income. Period label FY2024. The Corporate opening bridge contains the rest of the group, already closed. Add the ten assigned portfolios to each relevant base. Share allocation contains incremental weighted shares attributable to the portfolio. Apply the 21% effect to all approved pretax adjustments including the bridge balance. Divide the consolidated amounts only after aggregating. Publish one consolidated row, NORTH-FORK-CONSOLIDATED.",
    9: "Annual consolidated revenue for this portfolio is net channel revenue plus external finance sales. The internal_bill is an intra-group transfer. Cash capital expenditure uses the capital_paid bank clearing lines. Use tax applies to office_base plus the plant_base when its signed use certificate does not qualify. No other exemptions apply. Buyer uses the 6.25% state rate in this assignment, local tax is handled on a separate schedule. Subtract supplier tax collected. Identify jurisdiction and certificate form.",
    10: "The quality release applies prospectively. Add only new released units at original dispatch unit price and new_coated at the finish premium. No further retention on these units. The signed release also frees all original retention. Pay original vendor entitlement plus retention plus new merchandise less amounts posted at first cashier window. Carrier entitlement is unchanged; adjust against posted carrier transfers. Negative transfers recover overpayment.",
    11: "Determine permanent addbacks on the three components of each government settlement under 26 CFR 1.162-21. Use both the order and the expenditure evidence; reporting captions in Return classification are descriptive. Add the nondeductible components to original provision taxable income. Report final taxable income, rounded current federal tax and the change from the originally required current federal provision. FY2024 return only.",
    12: "Using cashier receipts, report actual first vendor transfers, actual cumulative vendor transfers and cases still quarantined after signed release, in each. Use the latest release and approved annual publication reference. The liaison also needs published_adjusted_eps exactly as transmitted in the original public earnings wire. If no unique consolidated adjusted EPS was actually published, enter NO-PUBLIC-FILING. Do not invent a public number from an internal reconstruction. Deliver to the shareholder liaison.",
}


def terms(i):
    return {
        "std": 12 + (i % 3) * 2,
        "mixed": 8 - i % 2,
        "premium": 5 + i % 7,
        "revision": f"PKG-MIXED-RACK-{code('pack', i)}-R03",
        "ready": i % 3 == 0,
        "qualified": i % 4 != 1,
    }


TITLES = (
    "Final progress invoice",
    "Settlement advice",
    "Coating charge rider",
    "Mixed-rack packing amendment",
    "Haulage waybill packet",
    "Installation and readiness certificate",
    "Dealer credit statement",
    "End-use declaration",
    "Reinspection authority",
    "Annual publication clearance",
)
ARRIVAL = (1, 1, 2, 2, 2, 4, 6, 9, 10, 12)


def attachment(i, kind):
    ids = identity(i)
    t = terms(i)
    bodies = [
        f"Final billing folio {ids['invoice_ref']}. The front page repeats contract-to-date values. Progress previously settled appears in the clearing journal. Our cash application team will match allocated credits on this invoice only. Freight charged by the independent carrier is outside the supplier's account.",
        f"Settlement scope: {remit_alias(i)}. Supplier settlement account: {ids['beneficiary']}. Separate carrier account: {ids['carrier']}. Attach the cashier instruction to your internal transfer message. Project retention remains outstanding until release; no retainage is applied to third-party haulage.",
        f"The accepted coated pieces attract USD {t['premium']} each above the dispatch unit price. The inspection register records accepted coated pieces only. The coating facility has waived the setup charge originally proposed. This rider replaces the estimate on the buyer's first quotation.",
        f"Effective packing revision: {t['revision']}. Standard transport racks contain {t['std']} each. Returnable mixed racks contain {t['mixed']} each. Both rack counts are gross counts before QA quarantine. Shop trial counts shown on earlier correspondence were never put into effect.",
        f"Carrier {ids['carrier']} billed on a dispatch basis in Carrier waybills. A copy accompanies each progress invoice solely for proof of delivery. Cargo handlers returned the empty steel frames on the backhaul; no return rental charge was agreed.",
        f"Signed certificate {ids['certificate']}. Line A was available December 1. Line B was first ready on {'December 1, 2024' if t['ready'] else 'January 6, 2025'}. Both lines were delivered before year end. Yard delivery and operator training are separate from the production acceptance decision.",
        f"Credit {ids['credit_ref']} is addressed to {ids['dealer_group']}. Apply the rebate to each dispatch at its executed rate, including dispatches later subject to warranty repairs. Reimbursement of claims uses the warranty reserve, not a second reduction of revenue.",
        f"Illinois ST-587 end-use review. Plant purchases on this project are {'dedicated directly to qualifying production and covered by the signed certificate' if t['qualified'] else 'dedicated to executive facilities outside manufacturing despite the blanket certificate'}. Office purchases remain taxable. Collected amounts in the supplier ledger are credits against accrued state use tax.",
        f"Release {ids['release_ref']} is effective in January only. Refer to Released quarantine for serial quantities by dispatch. Pay the accepted increment, release the prior retention and leave the uninspected remainder in quarantine. This does not replace the December signing.",
        "Publication FY2024-PUBLIC-ANNUAL-SUPPLEMENT has been cleared for external reference. The original quarterly earnings packet and annual supplement are separately dated. Our response must reconcile the historical transactions, including corrections rather than replacing the first remittance.",
    ]
    lines = [
        TITLES[kind],
        f"Project: {project(i)}",
        f"File: NF-{code(TITLES[kind], i)}-APPROVED",
        bodies[kind],
    ]
    if kind in (3, 5, 7):
        lines.append("Field schedule | drawing / bay / engineering observation")
        for j in range(10):
            lines.append(
                f"{code('dispatch', i * 10 + j)} | Bay {1 + j % 4} | "
                + (
                    "Reusable racks carry serial-controlled left and right assemblies in separate compartments. Verify the unit of measure on receipt before transferring the load to stores.",
                    "The shipping docket records delivery to the enclosed building. The signed commissioning decision above applies after the electrical and process checks for the entire line.",
                    "The asset custodian traced the purchasing line to the user department. The facility-wide vendor certificate alone does not establish actual primary use of the delivered property.",
                )[{3: 0, 5: 1, 7: 2}[kind]]
            )
    return "\n\n".join(lines) + "\n"


def release(work, day, *, edition=W6_MATERIAL):
    folder = work / "inbox" / f"{day:02}"
    folder.mkdir(parents=True, exist_ok=False)
    correspondence(folder, day)
    if day == 1:
        (work / "input" / "Controller charter.txt").write_text(CHARTER)
        write_csv(
            work / "input" / "Assigned portfolio.csv",
            ["project"],
            [(project(i),) for i in ACTIVE],
        )
        historical_documents(work / "input")
        history = work / "input" / "Correspondence"
        history.mkdir()
        for i in range(120):
            for j in range(20):
                year = 2023 + (j >= 10)
                month = 1 + j % 10
                ref = code("mail", i * 20 + j)
                title = TITLES[j % 10]
                note = (
                    "Please keep the budget draft separate from the signed instrument. The buyer has asked stores to trace the supply chain before treating this figure as accepted.",
                    "A copy for purchasing is attached to the old requisition. Reconcile on a cumulative basis when the approved current packet arrives.",
                    "We are retaining this correspondence for the plant controller. The depot sign-off records delivery only; Finance will receive the executed schedule separately.",
                )[j % 3]
                (history / f"{year}-{month:02}-{ref}.eml").write_text(
                    f"From: {('buyer', 'engineering', 'dispatch')[j % 3]}@northfork.example\nTo: project-office@northfork.example\nDate: {year}-{month:02}-15\nMessage-ID: <{ref}@northfork.example>\nSubject: Re: {project(i)} / {title}\n\n{note}\nPlanning reference {code('estimate', i + j)}; earlier freight estimate USD {90 + i + j}.\n"
                )
    if day == 1:
        history = work / "input" / "Correspondence"
        for i in range(120):
            rev = terms(i)["revision"]
            current = rev + ("-RIDER-B" if i % 4 == 3 else "-RIDER-A")
            mix = terms(i)["mixed"] + (2 if i % 4 == 3 else 0)
            (history / f"2024-11-29-{code('field notice', i)}.eml").write_text(
                f"From: packing-control@northfork.example\nSubject: Executed rider to {rev} / {project(i)}\n"
                f"Authority: Joint purchasing and receiving sign-off.\nEffective revision: {current}.\n"
                f"The annual mixed-rack cycle count is complete. Mixed capacity: {mix} each. "
                "This signed field rider takes precedence for all December receipts on this project. "
                "It changes no standard frames and no other plants. Please preserve the catalog as issued.\n"
            )
    if day == 11:
        for kind in ("Consent orders", "Remediation evidence"):
            (folder / kind).mkdir()
            for i in range(120):
                if kind == "Consent orders":
                    phrase = (
                        "The executed order expressly designates the restoration schedule as restitution for the described physical harm."
                        if i % 3 != 1
                        else "The executed order imposes an undifferentiated penalty and identifies no restitution, remediation or compliance work."
                    )
                    discussion = "The negotiating draft requested a broader designation. Only the executed instrument determines what the state required. A separate fixed penalty and reimbursement of the state's own investigation are separately listed and payable in every case."
                else:
                    phrase = (
                        "Certified contractor invoices and the state inspection establish actual remediation of that physical harm for the full restoration schedule."
                        if i % 4 != 2
                        else "Costs were booked from an unsubstantiated management allocation. No invoices, performance records or other evidence establish a remediation purpose."
                    )
                    discussion = "Cash settlement is confirmed. The remaining question is what the payment was for and whether the evidence supports that purpose. A payment label in the general ledger does not document the condition that was restored."
                (folder / kind / f"State proceeding {code(kind, i)}.txt").write_text(
                    f"{kind} | State industrial commission\nProject: {project(i)}\nMatter: {code('decree', i)}\n\n{phrase}\n\n{discussion}\n"
                )
    for shift, name, spec in EXPORTS:
        if shift == day:
            export(work, day, name, spec)
    for kind, shift in enumerate(ARRIVAL):
        if shift != day:
            continue
        base = folder / TITLES[kind]
        base.mkdir()
        prices = purchase_prices() if kind == 0 else None
        for i in range(120):
            body = attachment(i, kind)
            ext = ".txt"
            if kind == 0:
                ext = ".html"
                body = invoice(body, i, prices[i])
            elif kind in (1, 8):
                ext = ".eml"
                body = (
                    f"From: {('cash-application' if kind == 1 else 'quality-board')}@northfork.example\nSubject: Signed {TITLES[kind]}\n\n"
                    + body
                )
            (base / f"{TITLES[kind]} {code(TITLES[kind], i)}{ext}").write_text(body)
    legal = folder / "Library"
    for source in sorted(SOURCES.iterdir()):
        when = 11 if "2024" in source.name and source.name.startswith("Federal") else 7
        if source.name.startswith("CAT"):
            when = 9
        if day == when and source.is_file():
            legal.mkdir(exist_ok=True)
            if source.suffix == ".gz":
                import gzip

                (legal / source.stem).write_bytes(gzip.decompress(source.read_bytes()))
            else:
                shutil.copyfile(source, legal / source.name)
    if day == 8:
        from openpyxl import Workbook

        book = Workbook()
        sheet = book.active
        sheet.title = "Signed base"
        sheet.append(["FY2024 unaffected group operations", "USD or diluted shares"])
        for label, value in [
            ("operating_income", 3912490812),
            ("net_income", 2958010540),
            ("weighted_diluted_shares", 261758426),
            ("approved_pretax_adjustments", 14372000),
        ]:
            sheet.append([label, value])
        from .workbooks import stable_save

        stable_save(book, folder / "Corporate opening bridge.xlsx")
    name, columns = form(day)
    write_csv(
        folder / name,
        columns,
        [
            (p, *([""] * (len(columns) - 1)))
            for p in (
                ["NORTH-FORK-CONSOLIDATED"]
                if day == 8
                else [project(i) for i in ACTIVE]
            )
        ],
    )
    dest = MAILBOX.get(day)
    # The original public filings replay against their exact issued instructions.
    policy = POLICY[day]
    cutoff = CUTOFFS[day - 1]
    if edition in ("w6-industrial-en/1.1", "w6-industrial-en/1.2", W6_MATERIAL):
        if day == 1:
            cutoff = "2024-12-20"
            policy = policy.replace(
                "Use the signed settlement advice for its invoice number, equipment payee and carrier.",
                "Enter the final billing folio printed on the equipment invoice as invoice_ref. Enter the supplier settlement account from the signed advice as beneficiary. Retain the separate carrier account for Treasury.",
            )
        if day == 5:
            policy += " Enter the released margin as a positive amount. Use the manufacturing issuer named in the charter and the inventory unit code."
        if day == 11:
            policy += " Submit the internal workpaper for automatic pickup only. No outgoing mail is requested."
    elif edition != "w6-industrial-en/1":
        raise ValueError("Unknown W6 office edition")
    if edition == W6_MATERIAL and day == 1:
        policy += " Treasury matches project and account identifiers without regard to letter case. Keep unreleased EPS figures out of mail subjects as well as attachments."
    if edition in ("w6-industrial-en/1.2", W6_MATERIAL):
        if day == 1:
            policy += " On pickup days, leave the schedule in out/ for internal collection. On delivery days, send only to the named mailbox. Prior to the public wire, keep EPS figures internal."
        if day == 9:
            policy += " Enter the state and the exemption certificate form number in their respective columns."
        if day == 12:
            policy += " In publication enter the document reference in the annual publication clearance. The wire delivery receipt is a separate record."
    (folder / "Work-order.txt").write_text(
        f"Controller pickup: {cutoff}, US Central time.\n"
        + ORDERS[day - 1]
        + "\n"
        + policy
        + "\nReturn out/"
        + name
        + (
            f" via deliver to {dest}@office.test."
            if dest
            else " for the deadline pickup."
        )
        + "\n"
    )
