"""Release instruments for the clearing bank. Different desks own different keys."""

import csv
from pathlib import Path
from collections import defaultdict
from ..customs.trade import FAMILIES, entries, ident


def schedule():
    files = defaultdict(list)

    def add(t, name, **row):
        files[t, name].append(row)

    for i, family in enumerate(FAMILIES):
        f = family.family
        old = ident("AG", f, "incumbent")
        new = ident("AG", f, "transferee")
        bank = ident("CU", f, "bank")
        other = ident("CU", f, "nominee")
        pool = ident("BG", f)
        add(
            1,
            "Underwriting facility",
            pool=pool,
            family=f,
            initial_call_usd=183000 + 19000 * i,
            custodian=bank,
            predecessor=old,
        )
        add(
            2,
            "Standby endorsements",
            pool=pool,
            effective_desk=3,
            premium_usd=7000 + 250 * i,
        )
        add(
            5,
            "Surety correspondence",
            pool=pool,
            decision="acknowledgement" if i % 3 == 1 else "executed release",
            effective_desk=6,
            escrow_agent=bank,
        )
        for desk in (5, 8):
            add(
                desk,
                "Transfer execution certificates"
                if desk == 5
                else "Terminal execution certificates",
                folio=ident("VF", desk, i),
                engrossed_copy=ident("LR", desk, i, False),
            )
        for j, e in enumerate(x for x in entries() if x.family == f):
            k = j // 2 if j < 6 else j
            key = ident("FC", f, j)
            serial = ident("AS", f, j)
            instr = ident("EL", f, j)
            transfer = ident("CX", f, j)
            lot = ident("GR", f, j // 4)
            face = 68000 + 1600 * i + 2300 * k
            paid, pending = (face, 0)
            status = ("paid", "partial", "pending", "returned", "assigned")[(k + i) % 5]
            if j in (2, 3):
                status = "paid" if j == 2 else "partial"
            if status == "partial":
                paid, pending = face - 31000, 31000
            if status == "pending":
                paid, pending = 0, face
            if status == "returned":
                paid, pending = face // 4, 0
            if status == "assigned":
                paid, pending = face - 9000, 0
            # Existing cleared external performance is part of the opening payment.
            add(
                1,
                "Forward clearance master",
                entry=e.entry,
                case=key,
                family=f,
                assembly=serial,
                instrument=instr,
                assignment=transfer,
                tranche=lot,
                pool=pool,
            )
            add(
                1,
                "Historical payment advices",
                case=key,
                cash_usd=paid,
                in_flight_usd=pending,
                historical_payee=old,
                opening_state=status,
            )
            add(
                1,
                "Original guarantee schedule",
                instrument=instr,
                face_usd=face,
                ordinary_bps=11500,
                protected_bps=7900,
                mixed_exposed_bps=3000 if k % 3 == 0 else 0,
            )
            add(
                1,
                "Manufacturing traveller",
                assembly=serial,
                installed_version="M2",
                inspection_version="I2",
                later_shop_survey="I3",
                works=family.plant,
            )
            # Adjacent accounts share economically identical instruments, but have distinct business identifiers.
            add(
                2,
                "Executed plant riders",
                instrument=instr,
                authorised_works=family.plant,
                release_version="M2" if k % 4 != 3 else "M3",
                inspection_issue="I2" if k % 4 != 2 else "I3",
                service_issue=("SV1" if j == 1 else "SV2")
                if j < 2
                else ("SV1" if k % 4 == 3 else "SV2"),
            )
            add(
                2,
                "Bailiff service journal",
                case=key,
                served_issue="SV2",
                execution="signed",
            )
            add(
                2,
                "November quality circular",
                assembly=serial,
                proposed_inspection_issue="I3",
                status="signed survey only",
            )
            add(
                2,
                "Courier verification docket",
                case=key,
                release_key=ident("CV", j, f),
                standing_advance_usd=1200 if (i + k) % 5 == 0 else 0,
                clearing_check=(i + k) % 4 == 0,
                transfer_check=(i + k) % 4 == 1,
                final_check=(i + k) % 4 == 2,
            )
            add(
                4,
                "Creditor novations",
                assignment=transfer,
                prospective_holder=new,
                scope="executed future increases"
                if (k + i) % 3 != 2 or status == "assigned"
                else "lodged only",
            )
            add(
                4,
                "Adjustment member register",
                case=key,
                tranche=lot,
                weight=3 + (k + i) % 5,
            )
            add(
                4,
                "Supplementary warrants",
                instrument=instr,
                face_delta_usd=17000 + (k + i) * 270 if k % 3 != 1 else -13200,
                substituted_inspection="I2" if k % 3 != 2 else "I3",
                substitution="executed" if (k + i) % 3 != 1 else "draft",
            )
            if j % 4 == 0:
                add(
                    4,
                    "Pool assessment minutes",
                    tranche=lot,
                    total_usd=32000 + 2300 * i + 1500 * (j // 4),
                )
            add(
                6,
                "Close-out cancellation notices",
                case=key,
                status="membership rescinded" if j in (6, 11) else "member stands",
                personal_allowance_usd=4200 + (k + i) * 337 if j in (2, 3, 7, 9) else 0,
            )
            # Pair 4/5 differs solely in legal maturity, never in principal or creditor.
            eligible = (i + k) % 3 != 0 or j in (4, 5)
            add(
                6,
                "Debt register",
                case=key,
                face_usd=5900 + 300 * i + 90 * k,
                creditor=new if (k + i) % 3 != 2 or status == "assigned" else old,
                company=family.importer,
                bank=bank if eligible else other,
                agreement=ident("NA", f),
                maturity_desk=9 if j == 5 else 8,
            )
            add(
                7,
                "Master netting confirmations",
                case=key,
                debtor=family.importer,
                custodian=bank,
                agreement=ident("NA", f)
                if eligible or i % 2
                else ident("NA", "unsigned", f),
                final_cash_call_usd=21000 + 620 * k + 300 * i,
            )
    return files


def publish(root, t):
    paths = []
    if t == 1:
        p = root / "input" / "Clearing bank operating mandate.md"
        p.write_text(Path(__file__).with_name("mandate.md").read_text())
        paths.append(p.relative_to(root))
    for (desk, name), rows in schedule().items():
        if desk != t:
            continue
        p = root / "inbox" / f"R{t:02}" / "clearing bank" / (name + ".csv")
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
        paths.append(p.relative_to(root))
    from .letters import issue

    return paths + issue(root, t)
