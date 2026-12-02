"""Build a live handover spreadsheet from the public service desk's retained registers."""

from .workbook import template


def router(reader, last_era=2, stale_bank=False, fixed_era=False):
    book = template()
    ws = book["Router"]
    cat = book.create_sheet("Assembly book")
    cat.append(
        (
            "Component",
            "Product",
            "Introduced",
            "Price",
            "Levy",
            "Months",
            "Mark at accession",
            "May mark",
            "September mark",
            "Parent",
            "Gen0 account",
            "Service",
            "Treasury",
            "Residual",
            "Index",
            "Ordinary bank",
            "Owner from May",
            "Export service",
            "Owner at accession",
        )
    )
    for p in reader.parts.values():
        company, acct = reader.original[p.code]
        service, treasury, residual = reader.companies.get(
            company, (company, company, company)
        )
        ix = (
            list(reader.companies).index(company) if company in reader.companies else -1
        )
        ordinary = ("7721", "8841", "9326", "4682")[ix % 4] if ix >= 0 else acct
        names = [
            p.names[max((v for v in p.names if v <= g), default=min(p.names))]
            for g in range(3)
        ]
        export = {
            "Alpha": "Helios-Core",
            "Boreal": "Cedar Export",
            "Cairn": "Delta Marine",
            "Dorian": "Vale Offshore",
        }.get(company, service)
        cat.append(
            (
                p.part,
                p.code,
                p.birth,
                p.price,
                p.levy,
                p.months,
                *names,
                company,
                acct,
                service,
                treasury,
                residual,
                ix,
                ordinary,
                reader.bank.get(ordinary, treasury),
                export,
                reader.original_owners[acct],
            )
        )
    n = cat.max_row

    # Each output looks up a real authority or a term in the identified assembly row.
    def field(column):
        return f"INDEX('Assembly book'!${column}$2:${column}${n},$A$9)"

    def day(cell):
        return f'IF(ISNUMBER({cell}),TEXT({cell},"YYYY-MM-DD"),{cell})'

    ws["A8"] = "Part register row"
    ws["A9"] = (
        f"=IFERROR(MATCH(J2,'Assembly book'!$A$2:$A${n},0),"
        f"MATCH(K2,'Assembly book'!$D$2:$D${n},0))"
    )
    ws["B8"] = "Applicable era"
    ws["B9"] = (
        f'=MIN({last_era},IF({day("A2")}<"2025-05-01",0,IF({day("A2")}<"2025-09-01",1,2)))'
    )
    if fixed_era:
        ws["B9"] = last_era
    ws["C8"] = "Original mandate"
    ws["C9"] = f"=OR(B9=0,{field('O')}<0)"
    ws["D8"] = "Receipt rail before September"
    ws["D9"] = (
        f'=IF(AND({field("C")}=0,G2<>"assessment",G2<>"tax",G2<>"arrears",'
        f'NOT(AND({field("J")}="Alpha",LEFT(H2,6)="INV-A-"))),"RC-"&(301+{field("O")}),{field("P")})'
    )
    ws["A5"] = (
        f'=IF(B9=0,{field("G")},IF(B9=1,{field("H")},IF(AND({field("C")}=2,C2="NA",'
        f'OR(B2=400,B2=710)),IF(B2=400,"400U","710D"),{field("I")})))'
    )
    ws["B5"] = (
        f'=IF(C9,{field("J")},IF(AND(B9=2,C2="EU",G2="spares",{field("O")}<4),{field("R")},'
        f'IF(OR({field("C")}=0,AND(B9=2,C2="NA",G2="spares",{field("J")}="Alpha",{day("D2")}<"2025-04-15"),AND(C2="EU",{day("D2")}<"2025-04-15",{day("E2")}<="2025-06-15"),'
        f'AND(F2&""="2024",{field("J")}="Alpha")),{field("L")},{field("M")})))'
    )
    ws["D5"] = (
        f'=IF(C9,{field("K")},IF(AND(B9=2,D9="7721",G2<>"arrears"),"HC-210",'
        f'IF(AND(B9=2,D9="8841",G2<>"tax"),"SW-246",IF(AND(B9=2,D9="8841",G2="tax",'
        f'{field("C")}=0),"BR-109",D9))))'
    )
    second = "FALSE()" if stale_bank else 'AND(B9=2,D5="8841")'
    ws["C5"] = (
        f'=IF(C9,{field("S")},IF(D5="BR-109",{field("N")},IF({second},"Meridian-Tax-B",IF(LEFT(D5,3)="RC-",{field("L")},'
        f'IF(D5="SW-246","Strait Works",IF(D5="HC-210","Helios-Core",{field("Q")}))))))'
    )
    ws["E5"] = (
        f'=IF(C9,{field("J")},IF(D5="BR-109",{field("N")},IF({second},"Meridian-Tax-B",'
        f'IF({day("I2")}<"2025-05-01",{field("N")},{field("M")}))))'
    )
    ws["F5"] = "=" + field("E")
    ws["G5"] = "=" + field("F")
    ws["H5"] = (
        f'=IF(AND(NOT(C9),D5="7721",LEFT(H2,6)="INV-A-",{day("E2")}<"2025-05-20"),'
        '"Alpha-HoldCo escrow","clearing")'
    )
    return book
