"""Business registers and the published, writable Treasury interface."""

import csv
from io import StringIO
from .cases import (
    AUDITS,
    DAYS,
    DISCLOSURES,
    ENTRIES,
    LABS,
    NAMES,
    PLANTS,
    PORTS,
    REFUNDS,
    sku,
    style,
)
from openpyxl import Workbook

INPUTS = (
    "day",
    "variant",
    "value_usd",
    "surface_pct",
    "mount_country",
    "compiled",
    "calibrated",
    "loop",
    "certified",
    "liquidation_day",
    "extra_bps",
)
OUTPUTS = (
    "tariff_code",
    "origin",
    "base_duty_usd",
    "additional_duty_usd",
    "total_duty_usd",
    "protest_last_day",
    "protest_open",
    "relief_available",
)
FORECAST = (
    "Treasury models four representative variants M1, M2, SHELL, SENSOR on the Forecast sheet. "
    "Place one case in row 2. Columns A:K take editable inputs (1=yes, 0=no); L:S are outputs. "
    "Use the ordinary product law and the temporary Northgate sensor waiver. Assume no private binding grants, "
    "no discretionary protest and a sensor installed in the designated class; the loop input controls actual eligibility. "
    "Prior to Day 205 use mounting country for electrical goods. A shell is finished in B. "
    "Use numeric 1/0 for protest_open and relief_available; report the latter only for an eligible in-window sensor of Z origin. "
    "Take additional rate from extra_bps. M1's HQ-402 relief requires certified=1. "
    "The protest is open starting on liquidation day and remains available on liquidation_day+180. "
    "Compute base and additional line amounts to cents and round total on the unrounded combined basis. "
    "Tax codes may be numeric or text. Return currency in USD."
)
WB_SIZES = (
    1800,
    720,
    610,
    565,
    520,
    495,
    470,
    450,
    435,
    425,
    415,
    410,
    405,
    400,
    390,
    380,
    370,
    360,
    350,
    0,
)
# Working set of 11,500 rows. Ledger tables below replace a portion of the historical lines.
WB_SIZES = WB_SIZES[:-1] + (11500 - sum(WB_SIZES[:-1]),)
REGIONS = ("North coast", "Central corridor", "Island lanes", "Harbor district")


def workbook(doc):
    n = doc.n
    s = doc.shift
    wb = Workbook()
    meta = wb.active
    meta.title = "Instructions"
    meta.append(["Register", doc.title])
    meta.append(["Book", doc.code])
    meta.append(["Meridian business day", DAYS[s - 1]])
    if n == 1:
        meta.append(["Handover", FORECAST])
        sheet = wb.create_sheet("Forecast")
        sheet.append([*INPUTS, *OUTPUTS])
        sheet.append([172, "M1", 1485000, 48, "Z", 0, 1, 0, 1, 20, 2500] + [None] * 8)
    else:
        sheet = wb.create_sheet("Appointments")
        sheet.append(
            [
                "arrival shift",
                "SKU",
                "plate mark",
                "commercial name",
                "retained specimen opens",
                "available sample question",
            ]
        )
        for number in range(1, 37):
            from .catalogue import product_release

            if product_release(number) > s + 2:
                continue
            future = [
                e for e in ENTRIES if e.number == number and s <= e.shift <= s + 2
            ]
            if not future:
                continue
            lab = LABS.get(number)
            # The docket shows the specimen and possible tests, not the decisive test.
            sheet.append(
                [
                    future[0].shift,
                    sku(number),
                    style(number),
                    NAMES[number - 1],
                    lab[0] if lab else "",
                    "Mechanical, optical or software certificate; consult actual product and operative decisions.",
                ]
            )
    sheet2 = wb.create_sheet("Signed records")
    sheet2.append(
        [
            "object",
            "date",
            "document",
            "merchandise",
            "entry value or refund",
            "custody information",
        ]
    )
    if n == 2:
        for ref, liq, sh, amt, authority in REFUNDS:
            if ref != "PX-537":
                sheet2.append(
                    [
                        ref,
                        liq,
                        "liquidation advice",
                        "previously filed",
                        amt,
                        "certified adjustment"
                        if sh <= s
                        else "expected credit; the certified adjustment advice is outstanding",
                    ]
                )
        for audit, case, stance, auth, dist, day, settle in AUDITS:
            if settle:
                sheet2.append(
                    [
                        case,
                        day,
                        "opening deficit",
                        "predecessor period",
                        settle,
                        "settlement register on audit",
                    ]
                )
    if n == 3:
        for plant, territory in PLANTS.items():
            sheet2.append(
                [plant, 1, "qualification", territory, "", "signed master VR-11"]
            )
    for e in ENTRIES:
        if s - 1 <= e.shift <= s:
            sheet2.append(
                [
                    e.id,
                    e.day,
                    e.batch,
                    e.product,
                    e.value,
                    "net invoice, allocated by buyer and vessel",
                ]
            )
    from .production import order, production_log

    book_map = (1, 1, 1, 1, 1, 1, 2, 3, 4, 5, 6, 6, 7, 8, 9, 10, 11, 12, 13, 14)
    siblings = [i for i, shift in enumerate(book_map, 1) if shift == s]
    if n == siblings[-1]:
        for e in ENTRIES:
            o = order(e)
            if e.shift == s and o:
                sheet2.append(
                    [
                        o["tag"],
                        e.day,
                        "tool pool warrant",
                        o["pool"],
                        o["face"],
                        o["warrant"],
                    ]
                )
    archive = wb.create_sheet("History")
    archive.append(
        [
            "record",
            "booking day",
            "trade lane",
            "product",
            "gross invoice",
            "return allowance",
            "inland freight",
            "net merchandise",
            "currency",
            "status",
            "tool pool",
            "period",
            "meter ticket",
            "revision",
            "approval",
            "unit class",
            "units",
        ]
    )
    populated = sum(
        max(0, z.max_row - 1) for z in wb.worksheets[:-1] if z.title != "Instructions"
    )
    period_rows = production_log(s) if s <= 12 else ()
    own = [
        row
        for j, row in enumerate(period_rows)
        if j % len(siblings) == siblings.index(n)
    ]
    for j, row in enumerate(own):
        archive.append(
            [
                f"MTR-{n:02}-{j:03}",
                DAYS[s - 1],
                "production meter",
                "shop custody",
                None,
                None,
                None,
                None,
                None,
                "meter entry",
                *row,
            ]
        )
    for j in range(1, WB_SIZES[n - 1] - populated - len(own) + 1):
        day = 1 - ((j * 17 + n * 11) % 812)
        prod = (j * 7 + n * 3) % 36 + 1
        gross = 28950 + (j * 3499 + n * 233) % 451832
        credit = (j * 661 + n * 87) % 6320
        freight = (j * 317 + n * 79) % 9000
        archive.append(
            [
                f"LH-{n:02}-{j:05}",
                day,
                REGIONS[(n + j) % 4],
                sku(prod),
                gross,
                credit,
                freight,
                gross - credit,
                "USD",
                ("liquidated", "closed adjustment", "on-account", "returned freight")[
                    j % 4
                ],
            ]
        )
    return wb


def csv_values(doc):
    sh = doc.shift
    j = doc.n
    day = DAYS[sh - 1]
    live = [e for e in ENTRIES if e.shift == sh]
    from .production import order, carriage_order

    if j == 0:
        header = [
            "shipment_id",
            "batch",
            "sku",
            "plate",
            "gross_usd",
            "packing_credit_usd",
            "net_customs_value_usd",
            "business_day",
            "status",
        ]
        data = [
            [
                e.id,
                e.batch,
                e.product,
                style(e.number),
                e.value + e.slot * 1571,
                e.slot * 1571,
                e.value,
                day,
                "ACCEPTED INVOICE",
            ]
            for e in live
        ]
        from .comparisons import CROSS

        header += ["fixture_invoice", "conditional_assist_usd", "tooling_traveller"]
        for entry, r in zip(live, data):
            cross = CROSS.get(r[0])
            r.extend(
                [
                    ("AC-" + str(9101 + entry.slot * 17 + sh * 657)) if cross else "",
                    cross[2] if cross else 0,
                ]
            )
        for e, r in zip(live, data):
            o = order(e)
            r.append(o["tag"] if o else "")
    elif j == 1:
        header = [
            "shipment_id",
            "serial",
            "plate",
            "packing_origin_label",
            "freight_via",
            "shipper",
            "destination",
            "status",
        ]
        from .comparisons import CROSS, FINDINGS

        header += [
            "executed_rider",
            "incorporation_exhibit",
            "condition_for_capitalisation",
            "placement_cell",
            "commissioning_branch",
        ]
        data = []
        for e in live:
            cross = CROSS.get(e.id)
            annex = (
                [f"AC-{9101 + e.slot * 17 + sh * 657}", cross[0], FINDINGS[cross[1]]]
                if cross
                else ["", "", ""]
            )
            data.append(
                [
                    e.id,
                    e.batch,
                    style(e.number),
                    "see production certificate",
                    PORTS[e.slot % 4],
                    NAMES[e.number - 1],
                    PORTS[sh % 4],
                    "landed",
                    *annex,
                    *(carriage_order(e) or ("", "")),
                ]
            )
    elif j == 2:
        header = [
            "line",
            "signed_day",
            "sku",
            "invoice_usd",
            "lot_mark",
            "original_basis",
            "status",
        ]
        data = [
            [
                ref,
                DAYS[ss - 1],
                sku(n),
                val,
                lot,
                "Bellport/reader" if n == 14 else "Bellport/plain shell",
                "predecessor signed",
            ]
            for ref, n, ss, val, lot in DISCLOSURES
            if ss == sh
        ]
    elif j == 3:
        header = ["account", "liquidation_day", "adjustment_usd", "status", "currency"]
        data = [
            [r, d, a, "signed recipient correction", "USD"]
            for r, d, opened, a, authority in REFUNDS
            if opened == sh
        ]
        if sh == 14:
            data.extend(
                [
                    [
                        q[0],
                        day,
                        q[-1],
                        "opening offer; actual order in posting advice",
                        "USD",
                    ]
                    for q in AUDITS
                ]
            )
    elif j == 4:
        header = [
            "shipment",
            "sku",
            "signed_batch",
            "gate",
            "handling_unit",
            "dock_ticket",
        ]
        data = [
            [
                e.id,
                e.product,
                e.batch,
                PORTS[e.slot % 4],
                e.slot + 2,
                "QC-" + str(e.number * 19 + 32),
            ]
            for e in live
        ]
    else:
        header = ["booking", "plate", "consignee", "packing_location", "memo"]
        data = [
            [
                e.id,
                style(e.number),
                NAMES[e.number - 1],
                PORTS[e.slot % 4],
                "Packing location is not proof of board processing",
            ]
            for e in live
        ]
    # Genuine administrative comparators carry closed/history status and structured data of their own.
    target = 15 + (sh * 19 + j * 17) % 53
    for n in range(target - len(data)):
        historic = f"AH-{sh:02}{j}-{n * 73 + 611}"
        if j == 0:
            row = [
                historic,
                f"P/{891 + n}",
                sku(1 + n % 36),
                style(1 + n % 36),
                157300 + n * 97,
                320,
                156980 + n * 97,
                day - 410 - n,
                "ARCHIVE RECONCILED",
            ]
        elif j == 1:
            row = [
                historic,
                f"RET-{n + 110}",
                style(1 + n % 36),
                "return stock",
                PORTS[n % 4],
                "Carrier stores",
                PORTS[(n + 2) % 4],
                "returned",
            ]
        elif j == 2:
            row = [
                historic,
                day - 480 - n,
                sku(1 + n % 36),
                78000 + n * 101,
                "D/warehouse",
                "historic unadjusted",
                "closed archive",
            ]
        elif j == 3:
            row = [historic, day - 740 - n, 512 + n * 19, "historical settled", "USD"]
        elif j == 4:
            row = [
                historic,
                sku(1 + n % 36),
                f"S/{n + 400}",
                PORTS[n % 4],
                n % 8 + 1,
                "previous call",
            ]
        else:
            row = [
                historic,
                style(1 + n % 36),
                "stores",
                PORTS[n % 4],
                "withdrawn loading slot",
            ]
        if j == 0:
            row.extend(["", 0, ""])
        if j == 1:
            row.extend(["", "", "", "", ""])
        data.append(row)
    data.sort(key=lambda r: str(r[0])[-3:])
    buf = StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(header)
    writer.writerows(data)
    return buf.getvalue()
