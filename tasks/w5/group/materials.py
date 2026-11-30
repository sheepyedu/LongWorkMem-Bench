from pathlib import Path
import shutil
from . import ledger as L
from .archive import packet, record
from ..materials import write, table
from tasks.w1.advanced_ledger import workbook


def release(work, t):
    root = work / "input"
    day = work / "inbox" / f"shift-{t:02}"
    day.mkdir(parents=True, exist_ok=True)
    # Prior close packets arrive in tranches as record rooms complete their inventories.
    months = {
        1: range(7),
        2: range(7, 10),
        3: [17],
        4: [10, 11],
        5: [12, 13],
        7: [14],
        8: [15],
        9: [16],
    }
    # Insurance sheets for the original cut must already be available. Later copies
    # are the district's full operating packet; the certified binder is on loan.
    for m in months.get(t, []):
        for d in range(12):
            packet(root / "District archive", d, m)
    if t == 1:
        write(
            root / "Controller/Operating-charter.md",
            Path(__file__).with_name("charter.md").read_text(),
        )
        table(
            root / "Engineering/Commissioning register.csv",
            "station,channel,commissioned_seats_per_rack,bench_seats_per_rack",
            [
                (L.station(i), L.key("CHANNEL", i), 3 + i % 4, 7 + i % 3)
                for i in L.STATIONS
            ],
        )
        table(
            root / "Registry/Corporate roll.csv",
            "entity,name,address,sponsor_district",
            [
                (
                    L.key("ENTITY", n),
                    L.company(n),
                    L.contact(n),
                    L.PORTS[n // 2] if n % 2 == 0 else "",
                )
                for n in range(24)
            ],
        )
        table(
            root / "Printing house/Depositions.csv",
            "press,months_covered",
            [(L.key("PRESS", p), 3 if p == 2 else 12) for p in range(3)],
        )
        workbook(
            root / "Board/June consolidation.xlsx",
            {
                "Planning": (
                    "station,seats,entity,arr,sponsor posted",
                    [
                        (
                            L.station(i),
                            14 + i % 13,
                            L.key("ENTITY", i // 2),
                            f"=B{2 if i % 7 == 0 else i + 2}*120",
                            0,
                        )
                        for i in L.STATIONS
                    ]
                    + [("PORTFOLIO", None, None, "=SUM(D2:D49)"), ("Closing day", 28)],
                )
            },
        )
        for i in L.STATIONS:
            d = i // 4
            n = i // 2
            leaf = L.key("LEAF" + L.leaf(i), i)
            minute = f"At installation {L.station(i)} the committee voted operating cover to leaf {leaf} under ticket {L.key('TICKET', i)}. The adjacent leaf under the same ticket continues solely for the teaching station. Use the certified binder for {L.MONTHS[(i * 7 + 3) % 18]}."
            _, body = record(d, i % 18, 8, 1000, minute)
            write(
                root / "Board minutes" / L.PORTS[d] / (L.key("MINUTE", i) + ".md"), body
            )
            grant = f"Deed {L.key('DEED', i)} covers {L.station(i)}. The current holder is {L.key('ENTITY', n)}. Day {L.transfer(i)} records a transfer to {L.key('ENTITY', n ^ 1)} as {'OBSERVATION' if i % 3 == 1 else 'EXECUTED'}. Panel signatory {L.key('OFFICER', i // 4)} has delegated authority for this installation. The clearing mandate of the current holder is {L.key('MANDATE', n)}. Its historic ancestor endorsement pays USD {100 + 3 * i} annually. Its district reserve rank is {i % 4 + 1} (lowest first), monthly relief USD {17 + i % 7} per excess pack."
            _, body = record(d, i % 18, 5, 970, grant)
            write(root / "Loan/Deeds" / (L.key("DEED", i) + ".md"), body)
            pack, floor, rate, protected = L.terms(i)
            workbook(
                root / "Purchasing" / (L.key("TARIFF", i) + ".xlsx"),
                {
                    "Executed terms": (
                        "station,state,pack,minimum,monthly_usd,protected",
                        [
                            (L.station(i), "PROPOSED", pack + 2, floor, rate - 10, 0),
                            (
                                L.station(i),
                                "COUNTERSIGNED",
                                pack,
                                floor,
                                rate,
                                protected,
                            ),
                        ],
                    )
                },
            )
        table(
            root / "Loan/Carry endorsements.csv",
            "district,facility,sponsor,permitted_currency,first_day,last_day",
            [
                (
                    L.PORTS[d],
                    L.key("FACILITY", d),
                    L.key("ENTITY", (d ^ 1) * 2),
                    "USD",
                    30 if d % 4 == 1 else 32,
                    31 if d % 4 == 1 else 33,
                )
                for d in range(12)
            ],
        )
        for d in range(12):
            data = []
            for i in range(4 * d, 4 * d + 4):
                for m in [(i * 7 + 3) % 18, (i * 7 + 4) % 18]:
                    for side in "EW":
                        data.append(
                            (
                                L.MONTHS[m],
                                L.key("TICKET", i),
                                L.key("LEAF" + side, i),
                                L.face(i, side)
                                + (0 if m == (i * 7 + 3) % 18 else (m + 1) * 11),
                                L.key("PRESS", i % 3),
                            )
                        )
            workbook(
                root / "Loan/Certified binder" / f"{L.PORTS[d]}.xlsx",
                {"Facsimiles": ("month,ticket,leaf,face_usd,press", data)},
            )
    elif t == 3:
        shutil.rmtree(root / "Loan")
    elif t == 5:
        table(
            day / "Allowance register.csv",
            "entity,claim_usd,authority",
            [(L.key("ENTITY", n), 1500 + 29 * n, L.action(n)) for n in range(24)],
        )
        table(
            day / "Correspondent statement.csv",
            "entity,status,usd",
            [
                (L.key("ENTITY", n), state, amount)
                for n in range(24)
                for state, amount in [
                    ("SETTLED", 300 + n),
                    ("IN TRANSIT" if n % 3 == 0 else "RETURNED", 110 + n),
                    ("APPROVED", 250),
                ]
            ],
        )
    elif t == 8:
        original = L.valuation([L.meter(i) for i in L.STATIONS], 30, False, {})
        table(
            day / "Inherited customer billing extract.csv",
            "station,entity,amount,desk",
            [
                (
                    L.station(i),
                    who,
                    arr + (1825 if i % 8 == 0 else 0),
                    L.contact((L.owner(i, 30) ^ 1) if i % 8 == 1 else L.owner(i, 30)),
                )
                for i, (who, arr) in sorted(original.items())
            ],
        )
        for d in range(12):
            _, body = record(
                d,
                17,
                2,
                1100,
                "Our last advice appears to include a commissioning or training item. Please compare the plant and appointed desk on the preserved dispatch to the executed entitlement. Some of the other notices on this extract have already been upheld.",
            )
            write(day / (L.PORTS[d] + " customer correspondence.eml"), body)
    elif t == 9:
        calendar = []
        offers = []
        for i in L.STATIONS:
            rule = L.decision(i)
            calendar.append(
                (
                    L.station(i),
                    L.key("ORDER", i),
                    L.key("OFFICER", i // 4 + (1 if rule == "OUTSIDE" else 0)),
                    "VACATE"
                    if rule == "VACATE"
                    else "RESTORE"
                    if rule == "RESTORE"
                    else "REPLACE",
                    "2026-10-01" if rule == "FUTURE" else "2026-09-28",
                    "2026-10-11" if rule == "LATE" else "2026-10-02",
                )
            )
            offers.append((L.key("ORDER", i), 460 + 7 * i))
        table(
            day / "Signed hearing calendar.csv",
            "station,order,signer,decision,effective,served",
            calendar,
        )
        table(day / "Financial enclosures.csv", "order,annual_usd", offers)
        table(
            day / "Escrow advices.csv",
            "facility,settlement_currency,perfection,rights",
            [
                (
                    L.key("FACILITY", d),
                    "USD" if d % 2 else "CAD",
                    "PERFECTED" if d % 4 == 1 else "PENDING",
                    1,
                )
                for d in range(12)
            ],
        )
        table(
            day / "Mutual orders.csv",
            "district,status,precedence",
            [
                (port, "RATIFIED" if d % 2 == 0 else "PROPOSED", "REVERSE")
                for d, port in enumerate(L.PORTS)
            ],
        )
    elif t == 11:
        from email.message import EmailMessage

        msg = EmailMessage()
        msg["From"] = "registry@office.test"
        msg["Subject"] = "Executed appointments and pending applications"
        msg.set_content(
            "The execution column governs service for this cut. Apply each appointment only to its named legal entity."
        )
        for state, ns in [("EXECUTED", range(1, 24, 5)), ("PROPOSED", range(0, 24, 5))]:
            msg.add_attachment(
                "entity,status,address\n"
                + "".join(
                    f"{L.key('ENTITY', n)},{state},{L.contact(n, True) if state == 'EXECUTED' else 'broker@office.test'}\n"
                    for n in ns
                ),
                subtype="csv",
                filename=f"Appointments-{state}.csv",
            )
        msg.set_boundary("NRG-APPOINTMENT-REGISTRY-2026")
        write(day / "Registry appointments.eml", msg.as_string())

    from . import appeals

    appeals.release(work, t)
