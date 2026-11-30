"""Print independently filed registers, loan copies, service mail and adjudications."""

from pathlib import Path
from .records import orders, window, permit, code, OFFERS
from ..revisions.materials import tables, recordmail, write, historical_item

PROJECT = "EQ-27"
STATES = ("ISSUE", "ESTIMATE", "STOP")


def exhibit(o, series, phase, period):
    """A chronological harbour hearing with independent receiving and accounts accounts."""
    site = o["site"]
    job = o["case"]
    desk = (
        "commissioning survey",
        "claims review",
        "pilotage hearing",
        "freight remittance",
    )[series % 4]
    title = f"{site} / {desk} / record {phase:02} / {period}"
    entries = [
        f"# {title}",
        f"The {site} secretary convened the {desk} to reconcile the quay operator's return against the carrier file for {period}. The working reference was {job}. That number describes the site appointment across fiscal periods. Check the project code on an endorsement before using it for a different commission.",
    ]
    for j in range(6):
        r = o["cells"][(phase + j) % 3]
        n = ((o["index"] * 29 + phase * 13 + j * 7) % 83) + 18
        detail = (
            f"The stores witness counted {n} units of {r['caption']}. The outside label records {r['serial']}. The manufacturer had reused the family caption on its reversible saddle, so the stores clerk recorded the casing suffix as well as the exhibit. A split shipping lot cannot be closed from the caption alone.",
            f"The terminal did not recognize an accounts approval as a cleared payment. Its original cash card was {r['bill']}; a proposed replacement carried a different effective date. In the {period} case the appellate office requested the actual clearing record before discharging the original obligation.",
            f"At {site} the operations supervisor could price a provisional vessel move before the inspector signed an issue licence. The commercial worksheet remained open for comparison. Printed permission to estimate did not instruct the crane drivers to place the assembly aboard, and no private award message was sent on that basis.",
            f"The booking officer compared two quoted spots for {n} pieces against the shared lift facility. Both offered enough capacity in isolation. Joint use depended on the signed bridge schedule, which was recorded separately from the carrier's quoted hire. The party who won the previous voyage was retained only if still feasible at the requested load.",
            f"The inspector retained file {r['entry']} as the receipt chain. An exhibit described two adjacent segments while only one was withdrawn. The other continued on its old tariff. To explain a later reinstatement the inspector retained the standing amendment as well as the earlier ancestral text.",
            f"The closing accountant recorded both a paid and an unposted line on the statement for {r['caption']}. The supplier's letter quoted a cumulative sum without deducting earlier settlements. The item could be closed only when the actual bank posting and the beneficiary acknowledgement agreed.",
        )[(series + j + phase) % 6]
        entries.append(
            f"## Testimony {j + 1} / {r['spec']}\n{detail}\n\n"
            + historical_item(series + o["index"], j + phase, site)
        )
    for j, c in enumerate(o["cells"]):
        entries.append(f"""### Annex {j + 1} — {c["caption"]}

The {site} landing sheet uses the carrier's frame reference, whereas the trustee's account statement is indexed by the predecessor posting. Under instrument {c["entry"]}, the physical witness retained casing {c["serial"]}. Do not allocate costs to the other article on exhibit {c["family"]} solely because the freight office grouped both articles into one journey. At the end of the accounting period, the signature of the terminal supervisor confirms custody. It does not establish when the cashier released money or whether the regulator permitted an external dispatch.

The reviewing clerk reconciled the carrier's schedule to the accounting series for {period}. The test for a charge against that commission is its own receipt, source register and effective date. If the instrument is subsequently referred, retain both the disposition at this cut and the later remedy. An unenrolled application can explain why a figure appears in correspondence while conferring no authority to apply it to the present contract.""")
    return entries


def longfile(path, o, series, phase, period, clauses):
    body = exhibit(o, series, phase, period)
    for j, line in enumerate(clauses):
        body.insert(2 + (j * 2 + phase) % max(1, len(body) - 1), line)
    write(path, "\n\n".join(body))


def publish(work, t, *, balanced_clock=False):
    root = work / "input"
    day = work / "inbox" / f"shift-{t:02}"
    if t == 1:
        write(
            root / "Desk/Satellite operations.md",
            Path(__file__).with_name("desk.md").read_text(),
        )
    from .appeals import appeals

    appeals(work, t, tables, write, longfile, balanced_clock=balanced_clock)
    for o in orders():
        n = o["index"]
        s = o["site"]
        cells = o["cells"]
        portfolio = o["case"]
        if t == 1:
            loan = [
                (
                    PROJECT,
                    portfolio,
                    n,
                    c["serial"],
                    c["case"],
                    c["entry"],
                    c["caption"],
                    c["family"],
                )
                for c in cells
            ]
            tables(
                root / "Loan" / f"Tide instrument book {n:03}.xlsx",
                [
                    (
                        "Adopted",
                        (
                            "project",
                            "order",
                            "number",
                            "serial",
                            "segment",
                            "receipt",
                            "designation",
                            "family",
                        ),
                        loan,
                    ),
                    (
                        "Training proof",
                        (
                            "project",
                            "order",
                            "number",
                            "serial",
                            "segment",
                            "receipt",
                            "designation",
                            "family",
                        ),
                        [("EQ-26", *r[1:]) for r in loan],
                    ),
                ],
            )
            tables(
                root / "Loan" / f"{s} interlock register.xlsx",
                [
                    (
                        "Recognition",
                        ("project", "licence", "board", "commission", "readout"),
                        [
                            (
                                PROJECT,
                                o["license"],
                                code("BOARD", s),
                                code("SITTING", s),
                                ("PORT", "YARD", "TOWER")[n % 3],
                            )
                        ],
                    )
                ],
            )
            rows = [
                (
                    PROJECT,
                    c["serial"],
                    rev,
                    c["rates"][rev],
                    code("ENDORSE", c["serial"], rev),
                )
                for c in cells
                for rev in ("T0", "T1", "T2")
            ]
            tables(
                root / "Satellite tariffs" / f"{s} signed prices.xlsx",
                [
                    (
                        "Endorsements",
                        ("project", "serial", "version", "rate", "authority"),
                        rows,
                    )
                ],
            )
            longfile(
                root
                / "Harbour correspondence"
                / s
                / "Beneficial payment appointments.md",
                o,
                3,
                1,
                PROJECT,
                [
                    f"Appointment | {PROJECT} | {c['spec']} | standing {c['oldpay']} | successor {c['newpay']}"
                    for c in cells
                ],
            )
            # Historical cases include bookings, cleared and unposted records and superseded orders.
            for h in range(8):
                y = f"EQ-{19 + h % 7}"
                folder = root / "Harbour records" / s / f"Terminal series {h + 1:02}"
                for series, name in enumerate(
                    (
                        "Surveyor transcript",
                        "Claims determination",
                        "Berth movement report",
                    )
                ):
                    longfile(folder / f"{name}.md", o, series, h, y, [])
                for j in range(8):
                    msg = code("ARCHIVE", s, h, j)
                    subject = (
                        "split landing",
                        "letter of subrogation",
                        "service dispute",
                        "closing account",
                    )[j % 4]
                    recordmail(
                        folder / f"{subject} - {j + 1:02}.eml",
                        msg,
                        code("THREAD", s, h),
                        "harbour-office",
                        f"{s} / {subject} / {y}",
                        "\n\n".join(exhibit(o, j, h, y)[1:4]),
                        ref=code("ARCHIVE", s, h, max(0, j - 1)),
                    )
                legend = code("PROCEDURE", s, h)
                marks = (
                    "ENROLLED-FACE-071",
                    "ENROLLED-FACE-017",
                    "ENROLLED-RETURN-071",
                )
                mapping = "\n".join(
                    f"Stamp | {legend} | {marks[(k + h + n) % 3]} | {v}"
                    for k, v in enumerate(("T0", "T1", "T2"))
                )
                recordmail(
                    folder / "Purchasing secretary - certified stamp schedule.eml",
                    legend,
                    code("THREAD", s, h),
                    "registrar",
                    f"{s} / {y} / delegated commercial stamp legend",
                    "\n\n".join(exhibit(o, 1, h, y)[1:4])
                    + "\n\n"
                    + mapping
                    + "\nThese local marks apply only when this precise register is incorporated in a signed commission. A later volume for a different commission does not withdraw this grant.",
                )
                # Retired voyages and adjacent-period transactions have the same casings.
                sheets = []
                for section in (
                    "Cash clearings",
                    "Receiver tallies",
                    "Provisional approvals",
                ):
                    rr = [
                        (
                            y,
                            cells[j % 3]["serial"],
                            code("HISTORY", s, h, j),
                            section,
                            1 + j % 21,
                            40 + (j * 7 + n) % 103,
                        )
                        for j in range(325)
                    ]
                    for ix, other in enumerate(orders()):
                        for j, c in enumerate(other["cells"]):
                            # Each independent advice is archived in a different voyage file.
                            for part, delta in enumerate((c["past"] // 2 + 2, -2)):
                                if (ix * 19 + j * 11 + part * 37) % 96 != (
                                    n - 1
                                ) * 8 + h:
                                    continue
                                line = (
                                    "EQ-27",
                                    c["serial"],
                                    code("HISTORY", c["bill"], part),
                                    "SETTLED TRANSIT ADVICE",
                                    delta,
                                    0,
                                )
                                rr.extend(
                                    [line, line]
                                )  # Exported copies of a single advice.
                                rr.append(("EQ-26", *line[1:]))
                    sheets.append(
                        (
                            section,
                            (
                                "project",
                                "casing",
                                "instrument",
                                "series",
                                "units",
                                "credit",
                            ),
                            rr,
                        )
                    )
                tables(folder / "Closed voyages.xlsx", sheets)
        if t == 2:
            rows = []
            for c in cells:
                rows.extend(
                    [
                        (
                            PROJECT,
                            c["case"],
                            c["spec"],
                            c["bill"],
                            "GROSS TARGET",
                            c["cap"],
                        ),
                        (
                            PROJECT,
                            c["case"],
                            c["spec"],
                            c["bill"],
                            "CLEARED",
                            c["past"] - c["past"] // 2,
                        ),
                        (
                            PROJECT,
                            c["case"],
                            c["spec"],
                            c["bill"],
                            "APPROVED",
                            c["approved"],
                        ),
                    ]
                )
            tables(
                day / "Cash manifests" / f"{s} provisional account.xlsx",
                [
                    (
                        "Statement",
                        ("project", "segment", "spec", "origin", "entry", "units"),
                        rows,
                    )
                ],
            )
        if t == 3:
            h = (n * 5) % 8
            legend = code("PROCEDURE", s, h)
            marks = ("ENROLLED-FACE-071", "ENROLLED-FACE-017", "ENROLLED-RETURN-071")
            claims = [
                f"Disposition | EQ-27 | {c['family']} | {c['serial']} | {legend} | {marks[(int(c['version'][1]) + h + n) % 3]}"
                for c in cells
            ]
            longfile(
                day / "Scope opinions" / f"{s} recorded findings.md",
                o,
                1,
                3,
                PROJECT,
                claims,
            )
        if t == 4:
            state, warrant = permit(o, 4)
            longfile(
                day / "Licence dockets" / f"{s} provisional licence.md",
                o,
                2,
                4,
                PROJECT,
                [
                    f"Interim licence | {portfolio} | {o['license']} | {state} | {warrant}"
                ],
            )
        if t == 6:
            rows = [
                (
                    PROJECT,
                    c["bill"],
                    c["spec"],
                    "EXECUTED" if c["changed"] else "DRAFT",
                    "SUCCESSOR",
                )
                for c in cells
            ]
            tables(
                day / "Subrogation" / f"{s} return endorsements.xlsx",
                [("Rulings", ("project", "origin", "spec", "status", "route"), rows)],
            )
        if t == 7:
            state, auth = permit(o, 7)

            setting = ("PORT", "YARD", "TOWER")[n % 3]
            keys = ("COPPER", "AMBER", "SILVER")
            mark = keys[(n + STATES.index(state)) % 3]
            paper = code("MINUTE", s, "R7")
            tables(
                day / "Signal gallery" / f"{s} witness returns.xlsx",
                [
                    (
                        "Endorsed",
                        ("project", "board", "mark", "decision"),
                        [(PROJECT, code("BOARD", s), mark, paper)],
                    ),
                    (
                        "Circulated",
                        ("project", "board", "mark", "decision"),
                        [
                            (
                                PROJECT,
                                code("BOARD", s),
                                keys[(keys.index(mark) + 1) % 3],
                                code("MINUTE", s, "draft"),
                            )
                        ],
                    ),
                ],
            )
            longfile(
                day / "Licence appeals" / f"{s} disposition.md",
                o,
                2,
                7,
                PROJECT,
                [
                    f"Binding minute | {paper} | meeting {code('SITTING', s)} | substituted authority {o['sign']}",
                    "The receiver proposed treating every signal as a release. The chair struck that paragraph. Decode the endorsed board at its commissioning setting with the incorporated instrument below. For unchanged authority carry the original warrant; a change of state consumes the substituted authority.",
                    *[
                        f"Interlock | {code('SITTING', s)} | {read} | {keys[(n + j + (0 if read == setting else 1)) % 3]} | {st}"
                        for read in ("PORT", "YARD", "TOWER")
                        for j, st in enumerate(STATES)
                    ],
                ],
            )
            rows = []
            manifest = []
            for high in (False, True):
                w = window(o, high)
                manifest.append(
                    (
                        PROJECT,
                        portfolio,
                        w["slot"],
                        w["case"],
                        w["qty"],
                        o["inbox"],
                        o["archive"],
                    )
                )
                for j, c in enumerate(OFFERS):
                    rows.append(
                        (
                            PROJECT,
                            w["case"],
                            c,
                            w["fixed"][c],
                            w["cents"][c],
                            cells[j % 3]["case"],
                            "YES" if j == n % len(OFFERS) else "NO",
                        )
                    )
                longfile(
                    day / "Bridge decisions" / f"{s} passage {w['slot']:02}.md",
                    o,
                    2,
                    7 + int(high),
                    PROJECT,
                    [
                        f"Bridge decision | {w['case']} | bar {w['blocked']} | disallow joint {w['paired'][0]} / {w['paired'][1]}"
                    ],
                )
            tables(
                day / "Pilotage programmes" / f"{s} hire sheets.xlsx",
                [
                    (
                        "Passages",
                        (
                            "project",
                            "order",
                            "slot",
                            "passage",
                            "qty",
                            "inbox",
                            "archive",
                        ),
                        manifest,
                    ),
                    (
                        "Hires",
                        (
                            "project",
                            "passage",
                            "position",
                            "fixed",
                            "cents",
                            "segment",
                            "concession",
                        ),
                        rows,
                    ),
                ],
            )
