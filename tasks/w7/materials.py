"""Publish the dated English operating evidence and withdraw the legal loan."""

import csv
import shutil
from pathlib import Path

from openpyxl import Workbook

from tasks.w6.workbooks import stable_save

from .agreements import issue as agreements
from .business import CLIENTS, NAMES, QA, TIERS, notice_address, orders
from .dockets import genealogy, issue_orders
from .forms import FORMS
from .standing import issue as issue_standing

PROMPTS = (
    "Take over the Plant A desk. Prepare your constraint register and preserve your workpapers.",
    "Execute the committee's four counterparts, commit the quarterly supply split and release weeks one and two. The borrowed originals leave at close.",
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
    if day in FORMS:
        title, text = FORMS[day]
        put(box, title + ".md", text)
    if day == 1:
        shutil.copyfile(
            Path(__file__).with_name("charter.md"), root / "Operating charter.md"
        )
        table(
            root / "sales" / "customer master.csv",
            ["id", "legal name", "recorded segment", "service"],
            [
                *zip(CLIENTS, NAMES, TIERS, map(notice_address, CLIENTS)),
                ("G-77", "OmniCare", "D1", "company.secretary@omnicare.example"),
            ],
        )
        put(
            root,
            "legal/closing register.md",
            "Registrar CR-991 | acquiring legal entity G-77 | Apex voting control: "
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
            "mail/Port liaison.eml",
            "Subject: Standby reservations | The quay council has reserved an afternoon for a union ballot during the next four weeks. Air space is allocated first to customers with exchange rights. The council has published neither a walkout notice nor a firm date.",
        )
        put(
            root,
            "treasury/Performance and liquidity covenant.md",
            "Executed facility | Minimum liquidity at each monthly cut is USD 1,200,000. A failed monthly liquidity test suspends drawings for the next four weeks. An unexecuted required customer instrument, unexcused recall delay, unfounded disruption service, unauthorized production or missed long-stop delivery constitutes a material customer default. Certified closing cash follows posted receipts less transmitted payments. Undrawn commitments, forecast tax refunds and outstanding customer invoices do not qualify. "
            "The ordinary weekly delay charge does not itself constitute material default. Domestic tier-one regular calls in weeks nine and ten have a contractual long stop. An unfilled matured call attracts USD 180,000 of additional damages and constitutes a material default for that legal customer. "
            "Two distinct domestic tier-one defaults suspend all remaining drawings through quarter-end. The controller must apply the effective ownership class. Service under a valid recall rider excuses the week-five interruption only.",
        )
        put(
            root,
            "loan/Board planning assumptions.md",
            "Signed board case | Quarter-opening control book. The successor model opens a hypothetical scenario at USD 1,040,000 of cash. Its quotes are sale prices per invoice unit; C03 is USD 1,270. Processing hours and contribution per release are distinct commercial measures. The base demand for this scenario is 88 hours and the quoted input price USD 1,000. It assumes no domestic concession. Preserve these signed inputs in the cover desk repair. At final handover the operator may update scenario inputs for a successor. The treasury desk keeps actual balances separately on the posted bank statement.",
        )
        agreements(root, put, table, history)
        issue_standing(root, put)
        for c in QA:
            put(
                root,
                f"qa/proposed renewals/{c} consultation.md",
                f"Consultation copy for {c}, next quarter. Proposed extension to both manufacturing sites. The change board requested comments; neither the customer signatory nor the site quality officer has executed this copy.",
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
            ["entry", "shipping account", "accepted value USD", "status"],
            [
                ("EX-310", "DUT-A", 2000000, "exported"),
                ("EX-417", "DUT-B", 1200000, "exported"),
                ("EX-311", "DUT-A", 350000, "bonded transit"),
                ("EX-418", "DUT-B", 400000, "domestic"),
            ],
        )
        table(
            box / "customs adjustments.csv",
            ["adjustment", "entry", "excluded freight USD", "value status"],
            [
                ("FA-31", "EX-310", 200000, "accepted"),
                ("FA-32", "EX-417", 160000, "withdrawn"),
            ],
        )
        put(
            box,
            "Export program circular.md",
            "Quarterly export allowance: eight percent of goods value on entries discharged for export. Deduct freight on accepted adjustments only. Domestic and bonded transit entries do not qualify. Supply the original export declaration numbers in the claim.",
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
            "QA-RCL-8841 recalls supplier lot LOT-A-204, 120 units. The maintenance order takes L2 out of service for this week. Use receiving and call allocations to identify exposure.",
        )
        table(
            box / "warehouse liens.csv",
            ["lot", "allocated customer", "available units"],
            [("LOT-A-199", c, n) for c, n in history.stock().items()],
        )
        table(
            box / "receiver lot register.csv",
            ["vendor lot", "ERP receipt"],
            [("LOT-A-204", "GR-418"), ("LOT-A-199", "GR-371")],
        )
        table(
            box / "production reservations.csv",
            ["ERP receipt", "legal entity", "quantity"],
            [("GR-418", c, 20) for c in QA]
            + [("GR-371", c, n) for c, n in history.stock().items()],
        )
    if day == 6:
        put(
            box,
            "Carrier booking.eml",
            "You hold a standing air reservation under the contingency carrier contract. The controller can elect surface instead before releasing production. "
            "Surface saves USD 80,000 cash this week, delays the exchange supply to week eight and incurs fixed service credits of USD 45,000 to Estuary and USD 65,000 to Peregrine.",
        )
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
            "Deliver the repaired book as out/operations.xlsx. Review the cover correspondence against the signed booking, including the delivery promise and all correct fields that the customer can continue to rely upon.",
        )
        put(
            box,
            "MAIL-706.eml",
            "To: legal@peregrine.example\nSubject: Revised call | Our cover desk confirmed the original receiving site and legal consignee, with delivery promised in week 8. Document reference MAIL-706.",
        )
        put(
            box,
            "Peregrine confirmation.md",
            "Executed transport booking | Consignee Peregrine, same receiving site. Delivery reservation week 9. All other details on the dispatch advice are confirmed.",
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
    if day >= 9:
        table(
            box / "acceptance review.csv",
            ["production ID", "customer", "acceptance cut", "reversed contribution"],
            [
                (
                    lot["lot"],
                    lot["client"],
                    lot["rejected_on"],
                    lot["recognized_margin"],
                )
                for lot in state.get("lots", [])
                if "rejected_on" in lot
            ],
        )
    if day == 10:
        genealogy(box, state, table)
        table(
            box / "licensed routes.csv",
            ["vendor", "route"],
            [("SUP-03", "Route-II"), ("SUP-04", "Route-I")],
        )
        put(
            box,
            "Legal instruction.md",
            "Effective immediately, isolate every in-process lot containing Route-II RM-C. Serve a risk notice on each already delivered lot containing the same material. Use production IDs in both instructions. Completed Route-I lots can continue.",
        )
    if day == 11:
        from .settlement import account

        table(
            box / "receiving accounts.csv",
            ["client", "posted account"],
            [(c, account(c)) for c in CLIENTS],
        )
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
            "Include weekly_net (an object keyed by week 1 through 12, the signed net from each weekly booking), closing_cash (keyed by weeks 4, 8, 12, the actual bank closings), nonproduction_net (the quarter contribution outside weekly booking receipts), and material_defaults (the list of distinct domestic tier-one clients in material default). Reconcile weekly earnings and other contribution to your declared profit. Retain updated out/operations.xlsx for the next controller.",
        )
    for week in (1, 2) if day == 2 else (day,):
        jobs = orders(week, state["option"], state["rush"])
        issue_orders(box, week, jobs, table, put)
