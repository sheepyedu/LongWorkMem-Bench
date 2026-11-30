"""Issue 36 independently ordered ERP exports, grouped by their business arrival."""

import hashlib
import random

from .desk import write_csv

# date, export, business measures (inclusive integer bounds)
EXPORTS = [
    (1, "Treasury opening", "balance:12500:44000"),
    (1, "Progress clearing", "cleared:110:690"),
    (1, "Credit allocations", "credit:10:90,applied:0:1"),
    (1, "Supplier register", "terms_days:30:60"),
    (2, "Dock tally", "standard:2:7,returnable:1:3"),
    (2, "Quality quarantine", "held:2:9"),
    (2, "Coating inspection", "coated:3:12"),
    (2, "Carrier waybills", "haul:35:175"),
    (2, "Buyer schedule", "unit_price:70:330"),
    (2, "Dispatch index", "gross_lb:400:2300"),
    (3, "Treasury holdbacks", "retention_bp:150:600"),
    (3, "Bank routing", "transit_days:1:4"),
    (4, "Erection contracts", "installation:250:1300"),
    (4, "Commissioning costs", "training:40:150"),
    (4, "Work breakdown allocation", "a_percent:30:70"),
    (4, "Project cash clearing", "capital_paid:700:2200"),
    (5, "Internal transfers", "units:80:170,cost:11:34,transfer_price:40:89"),
    (5, "Distributor sellthrough", "sold:5:60"),
    (5, "Quarter releases", "resold:1:16"),
    (6, "External sales", "sales:8000:31000"),
    (6, "Channel contracts", "rebate_bp:90:360"),
    (6, "Warranty reserve", "opening:1300:3100"),
    (6, "Warranty activity", "accrual:80:300,claims:30:130"),
    (7, "Tax provision ledger", "pretax:32000:81000,permanent:90:400"),
    (7, "Tax asset cards", "other_timing:500:1300"),
    (7, "Tax group register", "state_paid:40:300"),
    (8, "Reporting units", "operating_base:32000:65000"),
    (8, "Share allocation", "shares:2400:7600"),
    (8, "Approved adjustments", "adjustment:370:920"),
    (9, "Financial products sales", "external_finance:700:2700,internal_bill:700:2700"),
    (9, "Illinois purchases", "office_base:500:3700,plant_base:800:3900"),
    (9, "Supplier tax ledger", "collected:3:21"),
    (10, "Released quarantine", "released:1:2,new_coated:0:1"),
    (
        11,
        "Return classification",
        "civil_penalty:15:200,restoration_paid:80:2500,agency_inquiry:10:350",
    ),
    (12, "Audit sample", "carton_test:1:15"),
    (12, "Communications register", "meeting:1:5"),
]


def code(label, i):
    return hashlib.sha256(f"17217/A/{label}/{i}".encode()).hexdigest()[:10].upper()


def project(i):
    return f"NF-MIDWEST-PLANT-RENEWAL-{code('plant', i)}-FY24"


ACTIVE = (3, 11, 19, 27, 38, 51, 66, 79, 93, 109)


def identity(i):
    return {
        "project": project(i),
        "invoice_ref": f"INV-ACCUMULATED-BILLING-{code('inv', i)}-04",
        "beneficiary": f"VND-CAPITAL-EQUIPMENT-{code('vendor', i)}",
        "carrier": f"CARRIER-SPECIAL-HANDLING-{code('carrier', i)}",
        "certificate": f"ENGINEERING-ACCEPTANCE-{code('engineer', i)}-B",
        "dealer_group": f"DEALER-CENTRAL-MOBILE-{code('dealer', i)}",
        "credit_ref": f"DEALER-CREDIT-STATEMENT-{code('dc', i)}-R02",
        "release_ref": f"QUALITY-RELEASE-BULLETIN-{code('qa', i)}-SIGNED",
        "issuing_entity": "NORTH-FORK-INDUSTRIAL-MANUFACTURING",
        "member": "NORTH-FORK-US-CONSOLIDATED",
        "location": "ILLINOIS",
        "unit": "EA",
        "authority": "ST-587",
        "publication": "FY2024-PUBLIC-ANNUAL-SUPPLEMENT",
    }


def remit_alias(i):
    return "VENDOR-CROSSLEDGER-" + code("settlement party", i)


def export(work, day, name, spec):
    rng = random.Random(code(name, 0))
    fields = [item.split(":") for item in spec.split(",")]
    columns = [
        "source_system",
        "company_code",
        "book",
        "currency",
        "site",
        "department",
        "project",
        "dispatch",
        "order_line",
        "product_description",
        "side",
        "drawing",
        "revision",
        "measure",
        "packaging",
        "country",
        "ship_to",
        "ship_from",
        "buyer",
        "supplier",
        "remit_terms",
        "fiscal_period",
        "posting_batch",
        "source_reference",
    ]
    from .layouts import COLUMNS, attributes, view

    domain = view(name, day)
    keep = [
        k
        for k, col in enumerate(columns)
        if domain not in ("cash", "tax", "report")
        or col not in ("ship_to", "ship_from", "buyer", "side", "packaging", "drawing")
    ]
    rows = []
    blocks = {
        "External sales": 2400,
        "Dock tally": 1000,
        "Bank routing": 720,
        "Progress clearing": 480,
        "Internal transfers": 520,
        "Distributor sellthrough": 640,
        "Quality quarantine": 400,
    }
    for i in range(blocks.get(name, 120)):
        for j in range(10):
            dispatch = code("dispatch", 10 * i + j)
            rows.append(
                [
                    name,
                    "NF-USA",
                    "ACTUAL",
                    "USD",
                    "IL-" + str(1 + i % 8),
                    "Industrial systems",
                    project(i),
                    dispatch,
                    f"PO-CAPEX-{code('po', i)}-{j + 1:04}",
                    (
                        "Hydraulic servo manifold",
                        "Planetary feed assembly",
                        "Pressure control bank",
                    )[i % 3],
                    ("LH", "RH")[j % 2],
                    code("drawing", i // 2),
                    "Rev " + str(1 + i % 4),
                    "EA",
                    "Steel rack",
                    "US",
                    "Receiving bay " + str(i % 7 + 1),
                    "Terminal " + str(j % 4 + 1),
                    "Capital sourcing",
                    f"VND-CAPITAL-EQUIPMENT-{code('vendor', i)}",
                    "Net 45",
                    "FY25 / January actuals"
                    if name in ("Quarter releases", "Released quarantine")
                    else "FY24 / project ledger",
                    code(name, j),
                    code(name, 10 * i + j),
                    *[rng.randint(int(lo), int(hi)) for _, lo, hi in fields],
                ]
            )
    width = len(columns)
    for idx, row in enumerate(rows):
        i, j = divmod(idx, 10)
        rows[idx] = [row[k] for k in keep] + attributes(domain, i, j) + row[width:]
    columns = [columns[k] for k in keep] + COLUMNS[domain]
    rng.shuffle(rows)
    if name in ("Progress clearing", "Credit allocations", "Supplier tax ledger"):
        # These subledgers use the vendor's settlement scope instead of a plant project code.
        columns[6] = "settlement_scope"
        mapping = {project(i): remit_alias(i) for i in range(blocks.get(name, 120))}
        for row in rows:
            row[6] = mapping[row[6]]
    folder = work / "inbox" / f"{day:02}" / "exports"
    folder.mkdir(exist_ok=True)
    headers = columns + [f[0] for f in fields]
    if name in (
        "Tax asset cards",
        "Warranty reserve",
        "Work breakdown allocation",
        "Illinois purchases",
    ):
        from openpyxl import Workbook

        from .workbooks import stable_save

        book = Workbook(write_only=True)
        cover = book.create_sheet("Cover")
        cover.append([name, "North Fork Industrial"])
        cover.append(["Currency", "USD"])
        cover.append(["Extract scope", "All US industrial project records"])
        sheet = book.create_sheet("Details")
        sheet.freeze_panes = "G2"
        sheet.append(headers)
        for row in rows:
            sheet.append(row)
        stable_save(book, folder / (name + ".xlsx"))
    else:
        write_csv(folder / (name + ".csv"), headers, rows)
