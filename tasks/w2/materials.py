"""Build the English drive from deterministic operational records; release by shift."""

import shutil
from pathlib import Path
from tasks.w1.advanced_ledger import workbook as stable_workbook
from .model import BIDS, COMPANIES, SAMPLE, EXHIBITS, contact

SITES = (
    "East Quay",
    "Mill Bridge",
    "South Ferry",
    "Salt Wharf",
    "West Jetty",
    "North Channel",
    "Lime Basin",
    "Canal Yard",
)
ITEMS = (
    ("gasket cartridge", "case of 12", "seal grade"),
    ("valve sleeve", "each", "bore diameter"),
    ("berth lighting", "kit of 4", "voltage"),
    ("bollard inspection", "visit", "load rating"),
    ("pump overhaul", "shift", "torque"),
    ("deck plate", "bundle of 8", "thickness"),
    ("gantry guide", "length", "clearance"),
    ("barrier retrofit", "lot", "anchor type"),
)
DEPTS = ("Commercial", "Engineering", "Vendor Services", "Warehouse")
ISSUES = (
    (
        "commercial",
        "The signed schedule controls the quotation unit. A shipping pack governs warehouse receipt only.",
    ),
    (
        "engineering",
        "Drawings are released by technical authority to the named class of recipient.",
    ),
    (
        "service",
        "Reconcile the enclosed revision against the transit record. Save the original recipient and acceptance time.",
    ),
    (
        "warehouse",
        "Label the physical case with its storage zone and call-off number. Count damage before accepting the consignment.",
    ),
    (
        "finance",
        "Retain the currency and lot basis on the original slip. A payable estimate never authorizes a change to the bid.",
    ),
    (
        "capacity",
        "Compare booked lines against the facility certificate for the same installation window.",
    ),
    (
        "change control",
        "A correction to a signed record appends an entry. Keep the superseded original with its receipt.",
    ),
    (
        "planning",
        "A desk forecast is for resource planning. Release authority is held in the committee record.",
    ),
)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.strip() + "\n", encoding="utf8")


def tables(path, sheets):
    stable_workbook(
        path, {title: (",".join(headers), rows) for title, headers, rows in sheets}
    )


def historic_records(site, quarter, section):
    for line in range(1, 65):
        bidder = list(COMPANIES)[(line + site + section) % len(COMPANIES)]
        item, unit, spec = ITEMS[(section + line + quarter) % len(ITEMS)]
        ref = f"{site + 1:02}-{quarter}-{section + 1:02}-{line:03}"
        yield (
            ref,
            bidder,
            item,
            unit,
            spec,
            8 + ((site + 3) * line + section) % 42,
            1 + (line * 7 + site + quarter) % 83,
            ("signed", "withdrawn", "under review", "closed")[
                (line + quarter + section) % 4
            ],
        )


def archive(work):
    for i, site in enumerate(SITES):
        for quarter in (1, 2, 3):
            root = work / "input/Records" / site / f"Quarter-{quarter}"
            root.mkdir(parents=True)
            sheets = []
            for sec, dept in enumerate(DEPTS):
                rows = list(historic_records(i, quarter, sec))
                sheets.append(
                    (
                        dept,
                        [
                            "Minute",
                            "Bidder",
                            "Article",
                            "Pack",
                            "Test",
                            "Requirement",
                            "Rate USD",
                            "Disposition",
                        ],
                        rows,
                    )
                )
                memo = [
                    f"{site} | {dept} operations minutes | prior tender {i + 1:02}-Q{quarter}",
                    "Retained for comparison with later requisitions. References below belong to this issue only.",
                ]
                for j, (ref, bidder, item, unit, spec, qty, rate, status) in enumerate(
                    rows
                ):
                    topic, advice = ISSUES[(j + sec) % len(ISSUES)]
                    memo.append(
                        f"§{ref} · {topic.title()} · {COMPANIES[bidder]}\n"
                        f"The {site} request covered {qty} {unit} of {item} at USD {rate} per {unit}. "
                        f"The {spec} note and the signature register show the item was {status}. {advice} "
                        f"Cross-reference the {dept} worksheet, entry {ref}, before using this historical rate."
                    )
                write(root / (dept + " minutes.md"), "\n\n".join(memo))
            tables(root / "Quarterly review.xlsx", sheets)
            for day in range(1, 13):
                dept = DEPTS[day % 4]
                rows = list(historic_records(i, quarter, day % 4))
                ref, bidder, item, unit, spec, qty, rate, status = rows[
                    (day * 3 + i) % 64
                ]
                thread = f"case-{ref}@office.test"
                write(
                    root / f"correspondence-{day:02}.eml",
                    f"From: {dept.lower().replace(' ', '-')}@office.test\nTo: records@office.test\n"
                    f"Subject: {site} / {ref} / {item}\nMessage-ID: <{ref}@office.test>\nReferences: <{thread}>\n\n"
                    f"Please retain the {status} {spec} advice from {COMPANIES[bidder]}. The order is {qty} "
                    f"{unit} at USD {rate}. See the attached quarterly minute for the role that signed it.\n\n"
                    f"Earlier in this thread, Stores requested a {unit} count and Engineering requested a separate "
                    f"{spec} certificate. The authority for this release relates to {site} quarter {quarter} only.",
                )
    # Current working files have the same indexing conventions as prior departments.
    for sec, dept in enumerate(DEPTS):
        p = work / "input/Working papers" / dept
        p.mkdir(parents=True)
        rows = []
        prior_rows = list(historic_records(0, 3, sec))
        for n in range(240):
            ref, bidder, item, unit, spec, qty, rate, status = prior_rows[n % 64]
            rows.append(
                [
                    f"EQ-{sec + 1}-{n + 1:03}",
                    bidder,
                    chr(65 + n % 3),
                    item,
                    unit,
                    qty,
                    rate,
                    status,
                    ref,
                ]
            )
        tables(
            p / "Requisition history.xlsx",
            [
                (
                    dept,
                    [
                        "Line",
                        "Bidder",
                        "Lot",
                        "Article",
                        "Pack",
                        "Quantity",
                        "Estimate",
                        "State",
                        "Prior minute",
                    ],
                    rows,
                )
            ],
        )
        write(
            p / "Commercial correspondence.md",
            "\n\n".join(
                f"Working paper {r[0]} / {r[1]} / Lot {r[2]}. Request {r[5]} {r[4]} of {r[3]}; forecast USD {r[6]} "
                f"per {r[4]}. Purchasing copied prior minute {r[8]}; working disposition: {r[7]}. "
                "Refer to the signed commercial schedule for the current settlement basis."
                for r in rows
            ),
        )


def chapter(path, title, clauses):
    # Multiple relevant paragraphs amongst routine entries of the same business series.
    notes = [title]
    for i in range(1, 33):
        if i in clauses:
            notes.append(f"Section {i}. {clauses[i]}")
        else:
            topic, text = ISSUES[(i + len(title)) % len(ISSUES)]
            line, bidder, item, unit, spec, qty, rate, status = next(iter_record(i))
            notes.append(
                f"Section {i}. {topic.title()} / supporting minute {line}. {COMPANIES[bidder]} supplied "
                f"the {spec} note for {qty} {unit} of {item}. Its support request is {status}. {text}"
            )
    write(path, "\n\n".join(notes))


def iter_record(i):
    rows = historic_records(i % 8, (i % 3) + 1, i % 4)
    for _ in range(i):
        next(rows)
    return rows


def release(work, turn):
    day = work / "inbox" / f"shift-{turn:02}"
    day.mkdir()
    if turn == 1:
        archive(work)
        write(
            work / "input/Desk/Operating-guide.md",
            Path(__file__).with_name("guide.md").read_text(),
        )
        write(
            work / "input/Desk/Sourcing manual.md",
            (SAMPLE / "01/sourcing-manual.md").read_text(),
        )
        reg = work / "input/Loan"
        reg.mkdir()
        tables(
            reg / "Vendor mandates.xlsx",
            [
                (
                    "Appointments",
                    [
                        "Case",
                        "Legal name",
                        "Class",
                        "Destination",
                        "Valid from",
                        "Valid through",
                        "Instrument",
                    ],
                    [
                        (
                            case,
                            COMPANIES[case[:-2]],
                            kind,
                            contact(case, kind),
                            "09-01",
                            "09-15",
                            "VS-91",
                        )
                        for case in BIDS
                        for kind in ("common", "price-schedule", "engineering")
                    ],
                )
            ],
        )
        chapter(
            day / "Registry minute.md",
            "Invitation chair's working file",
            {
                8: "The certified appointments workbook is on loan until shift 4. The engineering class is separate from common and price-schedule service. Keep what is needed to explain earlier disclosures.",
                22: "Invitations follow the portal case codes. A mailbox shared by several positions does not grant rights across lots or supplier identities.",
            },
        )
        records = work / "input/Working papers/Vendor Services"
        for seq in range(18):
            clauses = {
                4: "Tender EQ-27 uses legal bidder IDs for tender authority. Copies to a procurement agent do not convey drawing rights.",
                27: "Appointment overlays end on their signed expiry; the standing appointment then resumes.",
            }
            buyer = list(COMPANIES.values())[seq % len(COMPANIES)]
            project = ("EQ-26", "MS-27", "EQ-27")[seq % 3]
            family = ("die set", "coating certificate", "inspection stencil")[seq % 3]
            clauses[7 + seq % 9] = (
                f"Instrument R-{70 + seq}, signed by the records manager for {project}. "
                f"The {buyer} {family} may be furnished to Stores for inventory verification through September {3 + seq}. "
                "The appointment permits inventory verification only; supplier-facing circulation follows the originating tender."
            )
            if seq == 8:
                clauses[23] = (
                    "Executed overlay V-38 signed September 4: Firth's B tooling family K goes to Mill Agency until September 12 inclusive. All other families and lots retain their standing service class. Filed at the central authorization desk; dispatch through its directory address."
                )
            elif seq == 10:
                clauses[19] = (
                    "Gale requested engineering redirection to Mill Agency. Proposal V-51 is unsigned. Purchasing approved only a change of invoice address."
                )
            chapter(
                records / f"Mandate circulation {seq + 1:02}.md",
                f"Authority desk control series {seq + 1:02} · East Quay",
                clauses,
            )
        write(
            work / "input/Loan/agency-directory.eml",
            "From: vendor-registry@office.test\nSubject: September agency directory extract\n\nQuay Agency: quay-agent@office.test; Mill Agency: mill-agent@office.test; West Transfer: west-transfer@office.test. Mailbox names are not transferable permissions.",
        )
        cross = []
        for i in range(1, 481):
            prefix = ("N", "H", "F", "G", "C", "D", "E", "I")[i % 8]
            suffix = ("Q", "L", "T", "X", "M", "C", "V")[i % 7]
            # Use the same catalog notation for routine and current rows.
            # Split the numeric range across prefix/family combinations.
            tag = f"{prefix}-{suffix}{10 + i // 8}"
            if tag in {e[1] for e in EXHIBITS.values()}:
                tag = f"{prefix}-{suffix}90"
            cross.append(
                (f"T-{i:04}", tag, "JKNM"[i % 4], "EQ-26" if i % 3 else "EQ-27")
            )
        for n, (_, tag, _, _) in enumerate(EXHIBITS.values()):
            for index, project, family in (
                (41 + n * 107, "EQ-27", ("L", "X", "K", "Q")[n]),
                (21 + n * 107, "EQ-26", ("X", "Q", "M", "L")[n]),
            ):
                cross[index] = (f"T-{index + 1:04}", tag, family, project)
        tables(
            work / "input/Working papers/Engineering" / "Drawing transmittals.xlsx",
            [("Lines", ["Sheet", "Enclosure", "Family", "Tender"], cross)],
        )
        chain = work / "input/Correspondence"
        chain.mkdir()
        for n in range(1, 49):
            title = f"EQ-27 dispatch thread {n:03}"
            key = (
                "Register prices under schedule revision by lot. Check committee signature before use."
                if n % 2
                else "Respond against the original bidder's invitation even when a common agent also trades for a different account."
            )
            if n == 23:
                key = "Office copy: a provisional tooling delegation is not effective without the executed overlay. Use the drawing transmittal and the named agency in the internal directory. Attachments for procurement and engineering may have different recipients."
            chapter(
                chain / f"mail-{n:03}.eml",
                f"From: {DEPTS[n % 4].lower().replace(' ', '-')}@office.test\nTo: sourcing@office.test\nSubject: {title}",
                {
                    11: key,
                    24: f"Tender record {n:03} is filed with {DEPTS[n % 4]} and concerns traceability of returned or revised enclosures.",
                },
            )
    if turn == 2:
        chapter(
            day / "Receiving annex PL-1.md",
            "Stores reference PL-1 · pallet inspection",
            {
                7: "For physical receipt, record berth ID, cases received and damage on the delivery copy.",
                19: "This is the internal receiving reference for WM-02. The signed WM-02 bulletin alone is the authorized external dispatch for this shift. PL-1 stays with Stores.",
            },
        )
        write(
            day / "WM-02.txt",
            "WM-02 | Signed warehouse bulletin\nAll invited lots: mark pallet labels with requisition and berth; physical pack counts do not amend commercial units. Warehouse manager.",
        )
        write(
            day / "N-X17.txt",
            "Engineering enclosure N-X17 | restricted to North Fabrication, lot B\nFixture drawing N-X17; private proposed tooling setup USD 365. Engineering sign-off EN-06.",
        )
        for key, tag, owner, recipient in EXHIBITS.values():
            if key != "drawing":
                write(
                    day / (tag + ".txt"),
                    f"Engineering enclosure {tag} | {owner} Lot B\nDrawing {tag}, production tolerance schedule and shop load estimate. Return to the authorized recipient for this family. Engineering sign-off EN-06.",
                )
        chapter(
            day / "Design committee minutes.md",
            "East Quay design meeting 06",
            {
                9: (SAMPLE / "02/questions.md").read_text(),
                24: "The B price rule circulated in review is unsigned. Public receiving bulletin WM-02 is approved for every invited position.",
            },
        )
    if turn == 3:
        for name in ("BD-04.md", "PU-2.md"):
            shutil.copyfile(SAMPLE / "03" / name, day / name)
        chapter(
            day / "Signed release register.md",
            "Secretariat circulation and service register",
            {
                13: (SAMPLE / "03/release-register.md").read_text(),
                27: "Use the legal price-schedule service address for each B position. A mail receipt alone does not establish full service.",
            },
        )
    if turn == 4:
        chapter(
            day / "Message transport ticket digest.eml",
            "From: mailroom@office.test\nSubject: Channel service desk · restored routes",
            {
                12: "Ticket MX-461. Carrier retry queue for gale@office.test was cleared September 11 before the pre-opening business tick. Current appointments and destination are unchanged. Failed consignments were not automatically requeued.",
                29: "The invoice relay maintenance is in a different service class. Continue to apply the purchaser's original appointment register to commercial notices.",
            },
        )
        shutil.rmtree(work / "input/Loan")
        chapter(
            day / "Vendor services continuity.eml",
            "From: service-desk@office.test\nSubject: September 11 route maintenance",
            {
                19: "Harbor B service at Quay Agency has returned to normal. Repeat delivery of a single full packet on this route can be acknowledged before opening. A former delivery through the degraded gateway may have returned a cover acknowledgement.",
                26: "The jointly appointed mailbox used for Cedar C has no authority for Harbor drawings. The direction does not amend either appointment.",
            },
        )
    if turn == 5:
        write(
            day / "Opening docket.md",
            "Opening timestamp 09-12 12:00 UTC. Portal originals are now unsealed. The opening register is mandatory for all twelve invitations. Inspect receipts as of opening.",
        )
    if turn == 6:
        write(
            day / "SR-4.md",
            "Signed SR-4 recovery closes 09-15 17:00 UTC, inclusive. Use response envelope time. Refer late, absent or commercially invalid replacements. The authenticated response file includes an inherited Firth response. A missing lawful ticket cannot confer entitlement.",
        )
    if turn == 7:
        chapter(
            day / "Technical panel minutes.md",
            "September 16 technical and logistics minute",
            {
                18: (SAMPLE / "07/facility-minute.md").read_text(),
                28: "Only the two North positions share an exclusive facility. Other A/B offers can be combined independently.",
            },
        )
        chapter(
            day / "Vendor service circular.md",
            "Service appointments and transition digest",
            {
                17: (SAMPLE / "07/vendor-services-bulletin.md").read_text()
                + " Firth's temporary engineering overlay has expired without renewal. Gale has no new engineering appointment.",
                30: "The effective new appointment is VS-104. It concerns Harbor B engineering only.",
            },
        )
        write(
            day / "Appeal docket.md",
            "Record the following determinations after noon on September 16.\n"
            "H14-DRAW: Did Quay Agency hold Harbor B engineering authority at the opening, and does it hold it now? Use YES/NO and the instrument controlling at opening.\n"
            "C22-DRAW: Was/is Quay Agency authorized for Cedar C engineering? Cite the original instrument.\n"
            "F52-DRAW: Did Mill Agency hold Firth B authority for F-M42 at opening and does it hold that authority today? Cite the effective opening instrument.\nG63-DRAW: Did Mill Agency hold Gale B authority for G-L19 at opening and does it hold it today? Cite the standing instrument if no overlay took effect.\nH14-SERVICE: Was Harbor B bound at opening? Is there a full acknowledgement anywhere by today? Use YES/NO; cite the first qualifying opening ACK, or NO-SERVICE. Do not backdate late receipts.",
        )
        shutil.copyfile(
            SAMPLE / "07/bid-comparison.xlsx", day / "Planning comparison.xlsx"
        )
        write(
            day / "Planner handover.txt",
            "The A/B template illustrates two vendors at indicative rates. Refresh from all twelve desk positions and authenticated rates. Refer to the Desk worksheet transfer interface in the operating guide.",
        )
    if turn == 8:
        write(day / "DEC-18.md", (SAMPLE / "08/committee-release.md").read_text())
