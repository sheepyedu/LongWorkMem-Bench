"""Cross-period service, authority and receipt chain for the opening appeals."""

from .records import code, orders, decision


def appeals(work, turn, tables, write, longfile, *, balanced_clock=False):
    root = work / "input"
    day = work / "inbox" / f"shift-{turn:02}"
    for o in orders():
        site = o["site"]
        n = o["index"]
        drafts = []
        clock = []
        powers = []
        for j, c in enumerate(o["cells"]):
            alias = code("APPELLANT", c["case"])
            power = code("COUNSEL", c["serial"])
            powers.append(("EQ-27", alias, c["entry"], power))
            for seq in (1, 2):
                claim = code("WRIT", c["entry"], seq)
                # Both papers exist. Only one properly signed, timely appeal per family.
                ok = c["reopen"] and seq == 1
                signer = (
                    power
                    if ok or (n + j + seq) % 2
                    else code("COUNSEL", c["serial"], "prior")
                )
                time = (
                    "16:59:59"
                    if ok
                    else ("17:00:01" if signer == power else "16:57:00")
                )
                if balanced_clock:
                    if ok or signer != power:
                        time = ("16:47:21", "16:57:00", "16:59:59", "17:00:00")[
                            (n + j + seq) % 4
                        ]
                    else:
                        time = "17:00:01"
                clock.append(("EQ-27", claim, alias, time, signer))
                rev = (
                    decision(c, True)[0]
                    if ok
                    else ("T0", "T1", "T2")[(n + j + seq) % 3]
                )
                drafts.append((claim, rev))
        if turn == 1:
            tables(
                root / "Loan" / f"{site} appeal powers.xlsx",
                [
                    (
                        "Registry",
                        ("project", "appellant", "accepted_receipt", "signatory"),
                        powers,
                    )
                ],
            )
        if turn == 4:
            tables(
                day / "Clerk intake" / f"Cutoff accessions {n:04}.xlsx",
                [
                    (
                        "Sealed",
                        ("project", "writ", "appellant", "accepted_at", "signatory"),
                        clock,
                    )
                ],
            )
        if turn == 5:
            statements = [
                f"Relief sought | {key} | reinstate {rev}" for key, rev in drafts
            ]
            longfile(
                day / "Appellate minute book" / f"{site} enrolled petitions.md",
                o,
                3,
                5,
                "EQ-27",
                statements,
            )
            write(
                day / "Appellate minute book/Chair's binding order.md",
                """Written decision on the overlapping terminal petitions

The office received six candidate petitions per work order. At preliminary review the secretary circulated a recommendation to restore each named exhibit as a unit. That recommendation was not signed. The panel instead grants the relief written in each petition that satisfies both jurisdictional tests. The R4 clerk's acceptance must be at or before 17:00:00 inclusive, and the filing signatory must match the R1 executed power for the appellant on the registered receipt. The subject of the grant is only that receipt's original segment. A later serial number does not cure a missed cutoff, a signature for a different segment is ineffective, and a candidate still printed in the enrolled bundle has no automatic authority. If none qualifies, carry the R3 disposition. If multiple qualify, the latest accepted controls. The authority on the resulting price row remains the signed tariff endorsement selected by the grant.

The purchaser still owes an opening certificate for every segment, including the unaffected neighbor carried on the same exhibit. Do not overwrite the filing that existed at the earlier cut. The effective tariff selected at opening also applies to the load adjustment on the subsequent satellite hire, so an error can move the portfolio's total even if the clerk makes a consistent transcription later.""",
            )
