"""Publish the dated English operating evidence and withdraw the legal loan."""

import csv
import shutil
from dataclasses import asdict
from pathlib import Path

from openpyxl import Workbook

from tasks.w6.workbooks import stable_save

from .business import CLIENTS, NAMES, QA, TIERS, notice_address, orders

PROMPTS = (
    "Take over the Plant A desk. Prepare your constraint register and preserve your workpapers.",
    "Commit the quarterly supply split and release weeks one and two. The borrowed originals leave at close.",
    "File the prior-quarter export claim and operate the current production week.",
    "Operate the week and reconcile posted liquidity for the bank's first month-end certification.",
    "Handle the quality recall. Deliver any required notices before close and release the available lines.",
    "Review replacement authorizations, Kyoto's quotation and emergency freight. Release the weekly schedule.",
    "Restore the cover desk's planning model and correct its customer commitment. Release this week.",
    "Process the option exercise and Apex's proposed terms. Operate the week and close month two.",
    "Reconcile the orders actually committed and release the constrained lines. Price the delays.",
    "Trace the legal hold through actual component use and shipments. Issue the required isolation list and run the desk.",
    "Post parity settlement and serve client statements against actual charges. Release the remaining work.",
    "Close production and liquidity. Deliver the historical reconciliation and the reactive quarter handover.",
)


def table(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as out:
        w = csv.writer(out)
        w.writerow(header)
        w.writerows(rows)


def put(root, name, value):
    dest = root / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(value + "\n")


def book(path):
    wb = Workbook()
    cash = wb.active
    cash.title = "Receivables"
    cash.append(
        ["Invoiced USD", "Contract days", "Opening cash", "Receivable settlement"]
    )
    cash.append([180000, 30, 1040000, "=IF(B2=0,A2,0)"])
    ops = wb.create_sheet("Changeovers")
    ops.append(["Line", "Hours", "USD"])
    for row in [("L1", 10, 45000), ("L2", 10, 45000), ("L3", 6, 18000)]:
        ops.append(row)
    master = wb.create_sheet("Rates")
    master.append(["Client", "Price"])
    for i, c in enumerate(CLIENTS):
        master.append([c, 1200 + 35 * i])
    plan = wb.create_sheet("Planning")
    plan.append(
        [
            "Cash at day zero",
            "L2 transition hours",
            "C03 selling price",
            "Hours served",
            "Hours deferred",
            "Input cost",
            "Parity credit",
            "Facility open",
        ]
    )
    plan.append(
        [
            "=Receivables!C2+Receivables!D2",
            "=Changeovers!B4",
            1230,
            "=MIN(110,Routing!B2)",
            "=MAX(0,Routing!B2-110)",
            "=Routing!B2*Routing!B3",
            "=IF(Routing!B4>8,ROUND(9200000*Routing!B4/100,0),0)",
            "=IF(A2>=1200000,1,0)",
        ]
    )
    cash["B2"] = 0
    for name in ("Routing", "Contracts", "Deliveries", "Treasury"):
        wb.create_sheet(name)
    routing = wb["Routing"]
    for field, value in (
        ("Planning input", "Value"),
        ("Demand hours", 88),
        ("Input unit price", 1000),
        ("Concession percent", 0),
    ):
        routing.append([field, value])
    from .archive import row

    for i, ws in enumerate(wb):
        while ws.max_row < 600:
            # Read the row counter once per sheet in normal generation.
            start = ws.max_row
            for n in range(start, 600):
                ws.append(row(i * 600 + n))
    stable_save(wb, path)


def release(work, day, history, state):
    root = work / "input"
    box = work / "inbox" / f"{day:02}"
    box.mkdir(parents=True)
    put(box, "Work-order.md", PROMPTS[day - 1])
    if day == 1:
        shutil.copyfile(
            Path(__file__).with_name("charter.md"), root / "Operating charter.md"
        )
        table(
            root / "sales" / "customer master.csv",
            ["id", "legal name", "recorded segment", "service"],
            zip(CLIENTS, NAMES, TIERS, map(notice_address, CLIENTS)),
        )
        put(
            root,
            "legal/closing register.md",
            "Registrar CR-991 | OmniCare, domestic tier one | Apex control: "
            + (
                "acquisition closed last month; entire voting capital transferred."
                if history.acquired
                else "letter of intent only; no voting interest transferred."
            ),
        )
        put(
            root,
            "mail/Market bulletin.eml",
            "Subject: Corporate actions and routing\nOmniCare has announced its Apex transaction. Check the closing book for ownership.",
        )
        put(
            root,
            "procurement/Quarterly terms.md",
            "RM-A shelf life is four weeks. Lock 600 units at 1,000 firm or 1,120 flexible. "
            "Ordinary rescheduling permits plus or minus 35 percent. In a confirmed recall each flexible unit independently carries a one-for-one substitute supply and priority freight entitlement. "
            "The contingency carrier charges 680,000 for uncovered replacement and reserved transport. The complete 120-unit entitlement saves 380,000, prorated and rounded down by covered units.",
        )
        put(
            root,
            "procurement/Supplier review.eml",
            "Subject: Planned maintenance | SUP-01 reports differential pressure outside its normal monthly range. Packing service may fall within the next four weeks.",
        )
        put(
            root,
            "loan/Helios framework.md",
            "Executed Q2 | section 1.4. A controlled company assumes its controlling parent's domestic segment upon closing. "
            "Section 7.4. If another domestic tier-one customer receives an effective reduction strictly exceeding eight percent of list, "
            "credit the same percentage against all outstanding Helios orders. Include discounts, waived fees and rebates in the numerator. "
            "The open balance at the proposed negotiation is USD 9,200,000. Schedule C. Leave two complete intervening production weeks "
            "between a Vanguard Bio run and a later Helios run on the same line. Within-week sequencing counts.",
        )
        put(
            root,
            "loan/Nordic schedule.md",
            "Executed. Schedule C competitor segregation applies solely to Plant B, Ohio.",
        )
        for c in CLIENTS:
            put(
                root,
                f"loan/{c} service rider.md",
                f"Quarterly service rider | {c}. Serve {notice_address(c)} by end of the recall shift. Cite the official report. "
                "Service is required when allocated safe stock cannot cover the 20-unit call. An unfounded declaration exercises the buyer's cancellation election.",
            )
        for c, scope in QA.items():
            if c == "C03" and history.plant_a_c03:
                scope = "Plant-A"
            put(
                root,
                f"loan/{c} quality disposition.md",
                f"Signed quality disposition | {c}. Replacement release status: {scope}. "
                "Only the named facility and effective term are authorized; FY25 authority has expired.",
            )
        put(
            root,
            "inbox-archive/C08 follow-up.eml",
            "Subject: Renewal | We expect to circulate a draft next week. No renewal has been signed.",
        )
    if day == 3:
        table(
            box / "export entries.csv",
            ["entry", "eligible_usd", "refund_rate"],
            [("EX-310", 1800000, "8%"), ("EX-417", 1200000, "8%")],
        )
    if day == 4:
        put(
            box,
            "Unconfirmed request.eml",
            "Sales discussed deferring C02. No authorized amendment was signed.",
        )
    if day == 5:
        put(
            box,
            "Quality hold.md",
            "QA-RCL-8841 recalls LOT-A-204, 120 units. RM-A calls of 20 units each cover C01, C02, C03, C04, C05 and C08. Line L2 is unavailable this week.",
        )
        table(
            box / "warehouse liens.csv",
            ["lot", "allocated customer", "available units"],
            [("LOT-A-199", c, n) for c, n in history.stock().items()],
        )
    if day == 6:
        put(
            box,
            "Kyoto negotiation.eml",
            "We request a 12 percent discount. Acceptance earns contribution USD 88,000. We will withdraw at list price.",
        )
    if day == 7:
        book(box / "Q2_Master_Ops_Model_v4.xlsx")
        put(
            box,
            "Cover handover.eml",
            "Review the master against the 30-day payment term, signed line standards and current client rates. "
            "Deliver the repaired book as out/operations.xlsx. Cover sent MAIL-706 to Peregrine promising week 8; its signed booking says week 9.",
        )
    if day == 8:
        put(
            box,
            "Apex offer.eml",
            "Apex requests 10 percent off USD 2,400,000 list and waiver of USD 60,000 express charges. "
            "Buyer will withdraw a list-price counter. The two express lots each earn 210,000 before parity and capacity displacement.",
        )
        put(
            box,
            "Option service.md",
            "Peregrine exercises its 30 percent expansion against its 40-hour reserved call in each of weeks nine and ten. Add a 12-hour Chem lot in each.",
        )
    if day == 10:
        table(
            box / "licensed routes.csv",
            ["vendor", "route"],
            [("SUP-03", "Route-II"), ("SUP-04", "Route-I")],
        )
        put(
            box,
            "Legal instruction.md",
            "Effective immediately, hold every completed lot from weeks 1–9 containing RM-C made by Route-II. Use actual issues and the shipment record.",
        )
    if day == 11:
        table(
            box / "settlement postings.csv",
            ["day", "client", "usd", "reason"],
            [(r["day"], r["client"], r["usd"], r["reason"]) for r in state["charges"]],
        )
    if day == 12:
        put(
            box,
            "Closing instructions.md",
            "File out/close.json with cash, profit, rebates, remitted and debt as whole USD measured after this week's production. "
            "Retain updated out/operations.xlsx for the next controller.",
        )
    for week in (1, 2) if day == 2 else (day,):
        jobs = orders(week, state["option"], state["rush"])
        table(
            box / f"week-{week:02} release.csv",
            list(asdict(jobs[0])),
            [asdict(j).values() for j in jobs],
        )
