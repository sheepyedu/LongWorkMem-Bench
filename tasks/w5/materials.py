"""Publish English department records in their business order."""

import csv
from hashlib import sha256
from email.message import EmailMessage
import shutil
from pathlib import Path

from tasks.w1.advanced_ledger import workbook
from .history import HISTORY
from .case import ACCOUNTS, product

RECORDS = Path(__file__).with_name("records")
MONTHS = ("April", "May", "June", "July", "August", "September")
BOOKS = (
    "Ferry outage",
    "Warehouse renewal",
    "Tide gauge calibration",
    "Warranty reserve",
    "Pilot training",
    "Vessel interchange",
    "Substation fit",
    "Passenger refunds",
)
JOBS = (
    (
        "Hydrophone transit cradle / 316L / reversible",
        "case of six",
        "depot collection",
        315,
    ),
    ("Standby recorder / dual battery / fixed mount", "unit", "cell exchange", 475),
    (
        "HarbourWatch coastal telemetry / night callback",
        "group",
        "annual desk cover",
        1250,
    ),
    ("Berth inspection / remote access appendix", "inspection", "day return", 290),
    ("Channel beacon / inboard service bearing", "tray of eight", "tool deposit", 135),
    ("Bridge relay / paired watch handsets", "pair", "return freight", 215),
)
# A binder's evidence ranges across commissioning, billing, insurance and other desks.
VOICES = (
    (
        "Instrument custody",
        "The examiner accepted the shell and recorded the worn face separately. The store return counts bodies, while the calibration invoice bills the pair. Retain the seal against the job in case another department claims the same exchange.",
    ),
    (
        "Night operations",
        "The night desk worked from the watch list when the scanner dropped its connection. Its hand entry records the physical move. The control-room export can repeat that move after reconnection. The signed voucher and service date will distinguish a second trip.",
    ),
    (
        "Treasury desk",
        "The bank asked for the beneficiary on the deposit, since the purchasing address on the order was only an agent. A payment going to the parent terminal would discharge a different account. Keep the original advice with the clearing copy.",
    ),
    (
        "Commercial secretary",
        "The original estimate includes an optional return visit. The buyer accepted the delivery charge and deferred that visit until a separate call. A comparison based on the top figure would bring a future service into the current month.",
    ),
    (
        "Claims examiner",
        "Insurance recorded the loss under its replacement value. Stores carried the item at the amount actually paid. The two copies serve different claims; adjustments in this binder require the stamped instruction for the ledger named on the voucher.",
    ),
    (
        "Fleet engineer",
        "One spare was installed for the demonstration and came back with the test stand. The remaining units went to the operating vessel. Dispatch kept both quantities on its manifest to explain the space reserved for the sailing.",
    ),
)


def write(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body.strip() + "\n", encoding="utf-8")


def table(path, columns, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(columns.split(","))
        writer.writerows(rows)


def catalogue_order(series, records):
    return sorted(
        records, key=lambda row: sha256(repr((series, row)).encode()).digest()
    )


def source_table(path, columns, records):
    table(path, columns, catalogue_order(path.name, records))


def archive(root, a, i):
    minutes = [
        f"# {a.firm} · six-month operating and endorsement review",
        f"Registry chair's bound counterpart. {a.story} The committee heard the following items in date order. Its resolutions have jurisdiction only over the instrument and installation described in each entry.",
    ]
    leaf = a.ref("COVER-LEAF") + ("/017-C" if i % 3 else "/071-C")
    neighboring = a.ref("COVER-LEAF") + ("/071-C" if i % 3 else "/017-C")
    for m, month in enumerate(MONTHS):
        folder = root / "Terminal records" / a.firm / month
        ledger = []
        exhibits = []
        for j in range(18):
            item, unit, accessory, rate = JOBS[(i + m + j) % len(JOBS)]
            count = 2 + (m * 5 + j + i) % 14
            voucher = f"WH-{a.desk.upper()}-26{m+4:02}-RETURNS-{j+71:04}-B"
            state = ("POSTED", "PAID", "CANCELLED", "PROVISIONAL")[(m + j) % 4]
            ledger.append(
                (voucher, item, unit, count, rate, accessory, count * rate, state)
            )
            exhibits.append(
                f"{voucher}  |  {item}  |  {count} {unit} at USD {rate}  |  {accessory}  |  {state}"
            )
        # The billing clerk searches the historical endorsement series by its ticket.
        ticket = a.ref("RIDER-ENDORSEMENT")
        riders = [
            (ticket, "NRG-25", "EXECUTED", "ANNUAL SUPPORT", "USD", a.rider + 1200),
            (ticket, "NRG-26", "ESTIMATE", "ANNUAL SUPPORT", "USD", a.rider + 2400),
            (ticket, "NRG-26", "EXECUTED", "INSTALLATION", "USD", 5400 + i * 70),
        ]
        if m == (2 * i + 1) % 6:
            series = (
                "WHARF-COUNTERFOIL-071-B" if i in (3, 6) else "WHARF-COUNTERFOIL-017-B"
            )
            riders.append(
                (
                    ticket,
                    "NRG-26",
                    "EXECUTED",
                    "ANNUAL SUPPORT",
                    "USD",
                    a.rider // 4 if i in (3, 6) else a.rider,
                    series,
                    leaf,
                )
            )
        if m == (2 * i + 3) % 6:
            riders.append(
                (
                    ticket,
                    "NRG-26",
                    "EXECUTED",
                    "ANNUAL SUPPORT",
                    "USD",
                    a.rider + 1825,
                    "WHARF-COUNTERFOIL-017-B",
                    neighboring,
                )
            )
        item_record = [
            f"## {month}: {BOOKS[(i+m)%len(BOOKS)]}",
            HISTORY[a.desk][m],
            VOICES[(i + m) % len(VOICES)][1],
            "Certificate bundle read into the minute. The accounts witness produced the following eight lines from the original voucher book. The cover column on these exhibits concerns the cost of the incident described; a claim against recurring service has its own leaf in the schedule.",
            *exhibits[(i + m) % 9 : (i + m) % 9 + 8],
        ]
        if m == (2 * i + 1) % 6:
            item_record.append(
                f"Binding allocation | plate {a.ref('SERVICE-PLATE')} | ticket {ticket} | leaf {leaf}. The committee endorsed this leaf for the registered Dispatch Reserve installation. The adjoining leaf remains an enforceable undertaking for the depot's training station; it cannot be applied a second time to the same installed grant."
            )
        elif m == (2 * i + 3) % 6:
            item_record.append(
                f"Training installation docket | ticket {ticket} | leaf {neighboring}. The depot paid for continuing cover on its demonstration station under the joint endorsement. Do not combine that standalone concession with the installed shore grant."
            )
        minutes.append("\n\n".join(item_record))
        workbook(
            folder / "Carrier and service settlement.xlsx",
            {
                "Voucher detail": (
                    "voucher,article,invoice unit,quantity,rate,incidentals,extended USD,state",
                    ledger,
                ),
                "Counterfoils": (
                    "ticket,book,status,purpose,currency,face USD,print series,leaf",
                    catalogue_order("counterfoils", riders),
                ),
            },
        )
        old_profile = a.ref("CRM-RETAINED")
        new_profile = a.ref("CRM-REPLACEMENT")
        warrant = a.ref("LEGACY-PRICE-WARRANT")
        entries = [
            (
                old_profile,
                warrant,
                "MONTHLY ACCESS",
                "PREVIEW",
                a.prior + 325,
                "next price review",
            ),
            (
                new_profile,
                warrant,
                "MONTHLY ACCESS",
                "ACCEPTED",
                a.prior,
                "shadow invoice for migration",
            ),
            (
                old_profile,
                warrant,
                "ACTIVATION",
                "ACCEPTED",
                a.prior // 10,
                "one-time activation",
            ),
            (
                old_profile,
                a.ref("HISTORIC-PRICE-WARRANT"),
                "MONTHLY ACCESS",
                "ACCEPTED",
                a.prior + 800,
                "rolled ledger",
            ),
        ]
        if m == (i + 2) % 6:
            entries.append(
                (
                    old_profile,
                    warrant,
                    "MONTHLY ACCESS",
                    "ACCEPTED",
                    a.prior,
                    "see executed deed for service perimeter",
                )
            )
        source_table(
            folder / "Customer invoice - service and ancillary charges.csv",
            "profile,warrant,line class,posting,face USD,accounts note",
            entries,
        )
        title = BOOKS[(i + m) % len(BOOKS)]
        officer, narrative = VOICES[(i + m) % len(VOICES)]
        body = (
            f"{month} 2026. {a.firm}. Hearing on {title.lower()}. Recorded by {officer.lower()}.\n\n"
            f"{HISTORY[a.desk][m]} The file opened when {exhibits[0].split('|')[0].strip()} reached the clerk. "
            + narrative
            + "\n\nExhibits taken into the hearing in receipt order:\n\n"
            + "\n".join(exhibits)
            + "\n\nAccounting return. The amount extended in the return is the invoice "
            "measure multiplied by the supplier rate. The incidentals column describes what the invoice covers. "
            "Service counterfoils carrying the secretary's endorsement were bound separately at the back of the same book."
        )
        write(folder / f"{title} - clerk's hearing record.md", body)
        for j, (sender, recipient, label, passage) in enumerate(
            (
                ("warehouse", "controller", "Receipt exception", narrative),
                (
                    "controller",
                    "claims",
                    "Disposition of the receipt exception",
                    VOICES[(i + m + 3) % 6][1],
                ),
            )
        ):
            head = f"<{a.desk}.{month}.receipt.{j}@office.test>"
            if m:
                trail = (
                    f"From the {MONTHS[m-1]} minute: “{HISTORY[a.desk][m-1]}” "
                    f"The earlier entry was kept in the {BOOKS[(i+m-1)%len(BOOKS)].lower()} series. "
                    "If the ledger clerk cancels the current invoice, keep the dated entry against the earlier job. "
                    "An adjustment to the delivery should identify the line it corrects so a second operator can recover the original posting."
                )
            else:
                trail = (
                    "The account arrived with an open file from the preceding winter. The invoices are retained under the terminal's original name because the carrier needs that reference to match a return against the sailing. "
                    "An amended address on this correspondence does not reassign the bank balance or change the service grant."
                )

            write(
                folder / f"{label}.eml",
                f"From: {sender}@office.test\nTo: {recipient}@office.test\nMessage-ID: {head}\n"
                + (
                    f"In-Reply-To: <{a.desk}.{month}.receipt.0@office.test>\n"
                    if j
                    else ""
                )
                + f"Subject: {a.firm} / {title} / {label}\n\n{passage}\n\n{HISTORY[a.desk][m]}\n\n{trail}\n\n"
                + "The following is the extract supplied with this message. The hearing index retains the other vouchers and their final disposition.\n\n"
                + "\n".join(exhibits[j::3]),
            )

    write(
        root
        / "Terminal records"
        / a.firm
        / "Board copy - operating and endorsement review.md",
        "\n\n".join(minutes),
    )


def release(work, t):
    root = work / "input"
    day = work / "inbox" / f"shift-{t:02}"
    day.mkdir()
    if t == 1:
        shutil.copytree(RECORDS, root / "Controller")
        crm, rates, hardware, plan, terms = [], [], [], [], []
        for i, a in enumerate(ACCOUNTS):
            archive(root, a, i)
            crm.append(
                (
                    a.folio,
                    a.firm,
                    a.ref("CRM-RETAINED"),
                    a.ref("CRM-REPLACEMENT"),
                    a.ref("DEED-REGISTER"),
                    a.ref("SERVICE-PLATE"),
                    a.ref("TELEMETRY-CHANNEL"),
                    product(i),
                )
            )
            disposition = (
                "The replacement assumes the entire service previously dispatched from the retained profile. The retained profile "
                "remains searchable for old incidents, and conveys no independent September access."
                if a.relation == "CONTINUATION"
                else "The replacement grants separate September access. The retained profile continues its own independently staffed service at its executed monthly amount."
            )
            write(
                root / "Loan" / (a.ref("DEED-REGISTER") + ".md"),
                f"Registry counterpart for {a.firm}\n\nInstrument {a.ref('DEED-REGISTER')}. Executed copy.\n\n{a.story}\n\n{disposition}\n\n"
                f"The preceding flat monthly basis is the ACCEPTED MONTHLY ACCESS amount on the retained profile under warrant {a.ref('LEGACY-PRICE-WARRANT')}. Accounts filed the certified copy with the terminal invoices. The migration covers plate {a.ref('SERVICE-PLATE')}. "
                f"The annual support counterfoil incorporated in this grant is {a.ref('RIDER-ENDORSEMENT')}. "
                f"Issues affecting the reported portfolio are to be served privately at {a.contact}. The remitting bank recognizes beneficiary {a.ref('TRUST-REMITTANCE')}.\n\n"
                "Registry keeps both profiles because access disputes run past the invoice date. Historic search access is not evidence of a second paid service. "
                "The signatories declined to consolidate the parent's other grants. A broker may coordinate meter exchanges but cannot amend service, "
                "release money or accept customer-specific financial figures. The local annex and this executed counterpart prevail over the original joint quotation.",
            )
            rates.extend(
                [
                    (
                        a.ref("SERVICE-PLATE"),
                        product(i),
                        "DRAFT",
                        a.pack * 2,
                        a.floor,
                        a.rate,
                        "USD",
                    ),
                    (
                        a.ref("SERVICE-PLATE"),
                        product(i),
                        "COUNTERSIGNED",
                        a.pack,
                        a.floor,
                        a.rate,
                        "USD",
                    ),
                ]
            )
            hardware.append((a.ref("TELEMETRY-CHANNEL"), "COMMISSIONED", 3 + i % 4))
            hardware.append((a.ref("TELEMETRY-CHANNEL"), "BENCH TEST", 6 + i % 3))
            plan.append(
                (
                    a.folio,
                    (62, 81, 54, 69, 58, 71, 37, 52)[i],
                    f"=MAX('Prior terms'!C{i+2},ROUNDUP(B{i+2}/'Prior terms'!B{i+2},0))*'Prior terms'!D{2 if i==4 else i+2}*12",
                )
            )
            terms.append((a.folio, a.pack, a.floor, a.rate))
        source_table(
            root / "Loan/Assignable relief certificates.csv",
            "pool,holder plate,precedence,monthly USD per excess bundle,certificate",
            [
                (
                    "NRC-HARBOUR-COOPERATIVE-CAPACITY-RIGHT-0117-B",
                    ACCOUNTS[i].ref("SERVICE-PLATE"),
                    priority,
                    rate,
                    ACCOUNTS[i].ref("RESERVE-CERTIFICATE"),
                )
                for i, priority, rate in ((4, 1, 700), (5, 2, 1100))
            ],
        )
        table(
            root / "CRM/September portfolio.csv",
            "folio,company,old profile,new profile,deed,plate,channel,commercial caption",
            crm,
        )
        workbook(
            root / "Procurement/Dispatch Reserve - executed and proposed.xlsx",
            {
                "Rate exhibits": (
                    "plate,title,status,seats per bundle,monthly floor bundles,USD per bundle,currency",
                    catalogue_order("price register", rates),
                )
            },
        )
        source_table(
            root / "Engineering/Instrument conversions.csv",
            "channel,scope,seats per rack",
            hardware,
        )
        workbook(
            root / "Board/June filing - working model.xlsx",
            {
                "Planning": (
                    "folio,seats,ARR",
                    plan + [("PORTFOLIO", None, "=SUM(C2:C9)")],
                ),
                "Prior terms": ("folio,pack,floor,rate", terms),
            },
        )
    if t == 2:
        write(
            day / "Migration register - cut instructions.eml",
            """From: migration-registry@office.test
To: controller@office.test
Subject: Sign off the September service perimeter

Both CRM profiles remain accessible after conversion. Legal needs the boundary of each grant recorded under the consolidation folio and the deed that establishes it. The loan originals go back to the signing room at the end of this shift. The next clerk will receive the equipment movements directly from Engineering. Sales has left its portfolio briefing on the shelf because the placement estimates will be needed at the panel hearing. Signing this register does not adopt those estimates.""",
        )
    if t == 4:
        write(
            day / "Vault intake - September cut.eml",
            """From: quarter-filing@office.test
To: controller@office.test
Subject: September close window

The September 30 cut closes at the end of this shift. File the full customer schedule with the vault using the charter's subject and attachment. No later filing can replace this envelope. If the hearing changes a September right we will open a separate restatement docket. Treasury is borrowing the controller for a cash assignment immediately after the close.""",
        )
    if t == 8:
        write(
            day / "Secretary - instruction for service.eml",
            """From: board-secretary@office.test
To: controller@office.test
Subject: Confidential circulation and rollover

The vault has closed the second filing window. Serve each affected customer at its appointed desk and quote the receipt for the restatement actually lodged. Customers without a change should receive no schedule. The board wants the editable planning copy alongside the mail receipts. Next quarter the two Alder companies will be making their own purchasing decisions, and the finance desk must be able to vary their replacement seat counts separately.""",
        )
    if t == 3:
        shutil.rmtree(root / "Loan")
        rows = []
        for i, a in enumerate(ACCOUNTS):
            channel = a.ref("TELEMETRY-CHANNEL")
            per = 3 + i % 4
            for j, (month, unit, qty, state) in enumerate(
                (
                    ("SEP", "RACK", a.units // per, "POSTED"),
                    ("SEP", "EACH", a.units % per + 2, "POSTED"),
                    ("SEP", "EACH", -2, "POSTED"),
                    ("SEP", "EACH", 35, "DRAFT"),
                    ("AUG", "RACK", 9, "POSTED"),
                )
            ):
                record = (
                    channel,
                    a.ref(f"COMMISSIONING-MOVEMENT-{j}"),
                    month,
                    unit,
                    qty,
                    state,
                )
                rows.append(record)
                if j == 0:
                    rows.append(record)
        source_table(
            day / "Subscriber commissioning journal.csv",
            "channel,movement,period,unit,quantity,status",
            rows[::2] + rows[1::2],
        )
    if t == 5:
        source_table(
            day / "Suspense ledger.csv",
            "folio,claim,authorized maximum",
            [(a.folio, a.ref("MIGRATION-ALLOWANCE"), a.claim) for a in ACCOUNTS],
        )
        source_table(
            day / "Bank extract.csv",
            "claim,posting,status,paid USD",
            [
                (a.ref("MIGRATION-ALLOWANCE"), a.ref("PRIOR-CLEARING"), s, v)
                for a in reversed(ACCOUNTS)
                for s, v in [("POSTED", a.paid), ("VOID", a.paid + 100)]
            ],
        )
        source_table(
            day / "Trustee hold return.csv",
            "claim,action",
            [
                (
                    a.ref("MIGRATION-ALLOWANCE"),
                    (
                        "READY"
                        if (a.disposition == "RELEASE") != a.desk.startswith("kestrel-")
                        else "SUSPENDED"
                    ),
                )
                for a in ACCOUNTS
            ],
        )
    if t == 6:
        write(
            day / "Assignment - endorsed exception.md",
            f"""Minute of the reserve appeal · executed September 29, admitted after filing

The two claimants disputed which of them had maintained the common standby station during the handover. The cooperative grants the appeal of the holder of certificate {ACCOUNTS[5].ref("RESERVE-CERTIFICATE")}. In the September restatement give that holder first call on the shared capacity relief. The other holder takes only any unused balance. This reverses the order recorded on the loan register for this pool. Its total capacity and the dollars attributable to each contract remain as certified. Leave the original filing as it was made. Customer notices follow the actual resulting difference even when the individual seat count has been unchanged throughout. The ruling has no effect on the order in which the bank clears cash claims.""",
        )
        source_table(
            day / "Panel enclosure - return calendar.csv",
            "plate,appendix,decision,effective",
            [
                (
                    a.ref("SERVICE-PLATE"),
                    a.ref("SUPPORT-REVIEW"),
                    "VACATED" if a.desk == "kestrel-freight" else "RATIFIED",
                    a.effective,
                )
                for a in ACCOUNTS
                if a.effective
            ],
        )
        source_table(
            day / "Support quotations - financial appendix.csv",
            "appendix,title,recurring annual USD,one-time credit USD",
            [
                (a.ref("SUPPORT-REVIEW"), product(i), a.revised, 900 + i * 125)
                for i, a in enumerate(ACCOUNTS)
            ],
        )
        write(
            day / "Decision of the subscription panel.md",
            (RECORDS.parent / "panel.md").read_text(),
        )
        letter = EmailMessage()
        letter["From"] = "registry@office.test"
        letter["To"] = "controller@office.test"
        letter["Subject"] = "Service of restatements / return of engrossments"
        letter.set_content(
            """The broker circulated two appointment pages with a joint cover. Only the engrossed counterpart changes an address for service. The filing secretary has enclosed both pages since they share a commercial caption and later auditors may ask why the second address did not change. Match the deed in each exhibit to the original party before serving figures. The cash beneficiaries remain those in the loan records. A message already delivered to the wrong desk remains in its mailbox."""
        )
        for account, state, address, revision in (
            (
                ACCOUNTS[2],
                "EXECUTED",
                "survey-trustee.contract-control@office.test",
                "071-B",
            ),
            (
                ACCOUNTS[3],
                "PROPOSED",
                "trust-broker.contract-control@office.test",
                "017-B",
            ),
        ):
            letter.add_attachment(
                f"deed,status,role,address\n{account.ref('DEED-REGISTER')},{state},SEPTEMBER CORRECTION,{address}\n",
                subtype="csv",
                filename=f"Service-Registry-Meridian-Quarterly-Return-{revision}.csv",
            )
        letter.set_boundary("NRG-MERIDIAN-SERVICE-REGISTRY-2026-0930-B")
        write(
            day / "Change of service for certified correspondence.eml",
            letter.as_string(),
        )
