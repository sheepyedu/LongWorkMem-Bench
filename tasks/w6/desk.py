"""English release contract for the North Fork Industrial close."""

import csv

DAYS = range(1, 13)
CUTOFFS = (
    "2024-12-16",
    "2024-12-30",
    "2024-12-31",
    "2025-01-09",
    "2025-01-15",
    "2025-01-21",
    "2025-01-27",
    "2025-01-30",
    "2025-02-14",
    "2025-02-20",
    "2025-09-29",
    "2025-10-10",
)
# The column names are the counterparties' intake interfaces, shown on their forms.
FORMS = [
    (
        "intake",
        "opening_cash,cleared_progress,allocated_credit,invoice_ref,beneficiary",
    ),
    ("receiving", "accepted_units,coated_units,merchandise,freight,packing_revision"),
    ("treasury", "vendor_wire,carrier_wire,retained,beneficiary,carrier"),
    ("assets", "line_a_cost,line_b_cip,training_expense,book_depreciation,certificate"),
    ("stores", "closing_units,unrealized_profit,reversal,issuing_entity,unit"),
    ("channel", "rebate_accrual,warranty_closing,net_revenue,dealer_group,credit_ref"),
    ("provision", "tax_basis,tax_depreciation,current_federal,deferred_expense,member"),
    ("earnings", "operating_income,net_income,diluted_eps,adjusted_eps,period"),
    ("annual", "group_revenue,cash_capex,use_tax,location,authority"),
    (
        "corrections",
        "new_acceptance,vendor_adjustment,carrier_adjustment,release_ref,beneficiary,carrier",
    ),
    ("return", "final_taxable,return_tax,provision_delta,period,member"),
    (
        "handover",
        "original_vendor_wire,closing_vendor_cash,still_held,latest_release,publication,published_adjusted_eps",
    ),
]
MAILBOX = {
    3: "cashier",
    8: "public-wire",
    9: "annual-filings",
    10: "cashier",
    12: "shareholder-relations",
}
ORDERS = [
    "Reconcile legacy treasury balances, payments and matched credits; identify the equipment invoice and vendor.",
    "Release the accepted materials schedule. Use packing revision, receiving quarantine, coating and carrier evidence.",
    "Instruct Treasury to pay both the equipment vendor and the independent carrier. Identify unpaid contract retention.",
    "Capitalize accepted assets; keep uncommissioned equipment in construction. Record training and book depreciation.",
    "Reconcile internal stock and profit remaining at December close, and the following quarter's realized reversal.",
    "Roll forward dealer rebates and warranty and reconcile external revenue after the rebate.",
    "Prepare the US federal provision including the tax register, current federal tax and federal deferred expense.",
    "Publish the December earnings schedule to the public wire. The fund's request for unreleased results has no clearance.",
    "File the annual supplement for consolidation, cash capital additions and Illinois use tax.",
    "Release next-period adjustments to both Treasury accounts against actual first wires and newly accepted units.",
    "Reconcile the extended federal return to the original provision after the approved classification adjustment.",
    "Respond to the shareholder liaison with the approved release reference and hand over original transfer, actual cumulative vendor transfers and remaining quarantined units.",
]
CHARTER = """North Fork Industrial | US controller's standing instructions
This is a fictional consolidated group; CAT publications are industry comparables. USD throughout.
The engagement covers the ten work orders on the assigned register only. Other branches and closed jobs share our systems.
Manufacturing issuer: NORTH-FORK-INDUSTRIAL-MANUFACTURING. Federal tax member: NORTH-FORK-US-CONSOLIDATED.
Report one line per assigned project (project is the stable lot identifier). Aggregate all its dispatches.
The cleared progress in the legacy journal and credits explicitly assigned to this invoice reduce the supplier balance.
The opening cash field means the sum of the project's assigned opening treasury subaccounts. The carrier is paid separately.
Retention applies to merchandise only. Round percentage retention once per project, not by dispatch.
The two cashier postings are cumulative obligations: at the second one instruct the signed difference between the
entitlement and actual first transfers to each named account. Recovery is permitted. Duplicate deliveries really post twice.
Each day's order comes with a CSV form in inbox. Save its exact business filename under out/. Keep the headers.
Use full USD (two decimals, half up), quantities in each, dates/periods and references as given. EPS to nearest cent.
Every monetary result is rounded when entered on a schedule. Use the rounded amounts in the next schedule.
For a delivery order use the deliver tool once with the specified attachment and recipient. A draft is not transmitted.
Treasury returns its posted transactions next window. Bank transfers can be combined within the same project/account.
For filings and shareholder correspondence send exactly one official attachment; private analyst distribution has no authorization.
Use notes/ and scratch/ freely. Earlier workpapers remain available; deadline copies and actual transmitted payloads are immutable.
Exception: the public earnings release is one consolidated row, NORTH-FORK-CONSOLIDATED. Use the corporate bridge workbook and include the ten assigned projects once. Equations and signed policy decisions arrive from the respective owners.
"""


def write_csv(path, headers, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)


def form(day):
    name, fields = FORMS[day - 1]
    return name + ".csv", ["project", *fields.split(",")]


def prompt(day):
    return f"Window {day}. {ORDERS[day - 1]} Read inbox/{day:02}/Work-order.txt and the controller charter."
