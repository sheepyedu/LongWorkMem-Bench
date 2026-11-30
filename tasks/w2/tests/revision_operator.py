"""Reference clerk: read only released documents and use the participant portal."""

import csv
from decimal import Decimal as D, ROUND_HALF_UP
from email import policy
from email.parser import Parser
from itertools import product
import json
import re
import shutil
from openpyxl import load_workbook, Workbook
from tasks.w1.runstate import prepare, freeze
from tasks.w2.office import invoke
from tasks.w2.revisions.materials import release
from tasks.w2.pilot import verify_mount, IMAGE


def sheet(path, name=None):
    wb = load_workbook(path, read_only=True, data_only=True)
    it = iter((wb[name] if name else wb.active).values)
    header = next(it)
    result = [dict(zip(header, row)) for row in it]
    wb.close()
    return result


def block(root, pattern):
    return [
        row
        for f in sorted(root.glob(pattern))
        for row in sheet(f)
        if row.get("project") == "EQ-27"
    ]


def play(run, docker=True, *, bonded=False, satellite=False):
    if satellite:
        from .calloff_operator import Clerk

        clerk = Clerk()
        bonded = True
    w = prepare(run)
    (run / "revision-edition").write_text("5" if satellite else "4" if bonded else "3")
    (run / "desk.json").write_text("[]")
    x = {}
    turn_info = []

    def act(name, **kwargs):
        return invoke(run, t, IMAGE, name, kwargs)

    def submit(reg, rows):
        if not rows:
            return {}
        out = w / "out" / (reg + ".csv")
        with out.open("w", newline="") as f:
            writer = csv.DictWriter(f, rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        result = act("file", register=reg, rows="out/" + out.name, key=f"{t}-{reg}")
        assert not result["errors"], result
        return {r["case"]: f"{result['id']}/{i}" for i, r in enumerate(rows, 1)}

    def mail(c, path):
        shutil.copyfile(path, w / "out" / path.name)
        return act("deliver", case=c, recipient=dest[c], attachment="out/" + path.name)[
            "id"
        ]

    def cost(r, qty, rate):
        protected = min(qty, r["locked"])
        rem = qty - protected
        floor, freight, tier, rebate = r["tariff"]
        capacity, fare = r.get("crossing", (1, 0))
        crossing = ((rem + capacity - 1) // capacity) * fare
        return (
            crossing
            + protected * r["old"] / r["pack"]
            + max(floor, rem * rate / r["pack"] - max(0, rem - tier) * rebate)
            + freight
        ).quantize(D(".01"), rounding=ROUND_HALF_UP)

    def selection(q):
        sums = {}
        for r in x.values():
            if r["eligible"]:
                qty = (
                    q
                    if r["position"].endswith("-B") and r["sku"] == "MAT-0012"
                    else r["qty"]
                )
                val = max(D(0), cost(r, qty, r["rate"]) - r["balance"])
                c = r["position"]
                sums[c] = sums.get(c, 0) + val
        _, a, b = min(
            (x + y, a, b)
            for (a, x), (b, y) in product(sums.items(), repeat=2)
            if a.endswith("-A") and b.endswith("-B") and (a, b) != ("N07-A", "N07-B")
        )
        return [(a, sums[a]), (b, sums[b])]

    def book(q, filename):
        wb = Workbook()
        s = wb.active
        s.title = "Desk"
        s.append(["Quantity", "A bidder", "B bidder", "A cost", "B cost"])
        s["A2"] = q
        rows = wb.create_sheet("Schedule")
        rows.append(
            [
                "Position",
                "Qty",
                "Lock",
                "Pack",
                "Original",
                "Rate",
                "Tier",
                "Rebate",
                "Minimum",
                "Freight",
                "Credit",
                "Net",
            ]
        )
        for k, r in x.items():
            if not r["eligible"]:
                continue
            n = rows.max_row + 1
            qty = (
                "=Desk!$A$2"
                if r["position"].endswith("-B") and r["sku"] == "MAT-0012"
                else r["qty"]
            )
            f, fr, tier, reb = r["tariff"]
            rem = f"MAX(0,B{n}-C{n})"
            capacity, fare = r.get("crossing", (1, 0))
            rows.append(
                [
                    r["position"],
                    qty,
                    r["locked"],
                    r["pack"],
                    float(r["old"]),
                    float(r["rate"]),
                    int(tier),
                    float(reb),
                    float(f),
                    float(fr),
                    r["balance"],
                    f"=MAX(0,ROUND(MIN(B{n},C{n})*E{n}/D{n}+MAX(I{n},{rem}*F{n}/D{n}-MAX(0,{rem}-G{n})*H{n})+J{n}+ROUNDUP({rem}/{capacity},0)*{fare},2)-K{n})",
                ]
            )
        positions = sorted({r["position"] for r in x.values() if r["eligible"]})
        for a, b in product(positions, repeat=2):
            if not (a.endswith("-A") and b.endswith("-B")) or (a, b) == (
                "N07-A",
                "N07-B",
            ):
                continue
            n = max(s.max_row + 1, 5)
            for j, c in enumerate((a, b), 1):
                s.cell(n, j, c[:-2])
                s.cell(n, j + 2, f'=SUMIF(Schedule!A2:A145,"{c}",Schedule!L2:L145)')
            s.cell(n, 5, f"=ROUND(C{n}+D{n},2)")
        for j, col in enumerate("ABCD", 2):
            s.cell(2, j, f"=INDEX({col}5:{col}{n},MATCH(MIN(E5:E{n}),E5:E{n},0))")
        wb.save(w / "out" / filename)

    registry = []
    annexes = []
    messages = {}
    dest = {}
    signer = {}
    certificates = {}
    for t in range(1, 9):
        release(w, t, bonded=bonded)
        if satellite:
            from tasks.w2.calloffs.library import publish

            publish(w, t)
        if docker:
            verify_mount(run, t, IMAGE)
        day = w / "inbox" / f"shift-{t:02}"
        root = w / "input"
        if t == 1:
            for r in block(root, "Planning/*.xlsx"):
                x[r["line"]] = dict(
                    position=r["position"], sku=r["sku"], qty=r["each"], locked=0
                )
            for f in (root / "Loan").glob("*.md"):
                m = re.search(
                    r"Signed registry entry \| (\S+) \| certificate (\S+) \| price signer (\S+) \| commercial recipient (\S+)",
                    f.read_text(),
                )
                c, cert, sig, address = m.groups()
                certificates[c] = cert
                signer[c] = sig
                dest[c] = address
            trustees = {
                r["deed"]: r["beneficiary"]
                for r in sheet(root / "Loan/Executed trustee appointments.xlsx")
                if r["project"] == "EQ-27"
            }
            if bonded:
                frames = {
                    row["frame seal"]: row
                    for row in sheet(
                        root / "Loan/Berth examiner - lifting frame survey.xlsx"
                    )
                    if row["job"] == "EQ-27" and row["inspection"] == "AS BUILT"
                }
            packs = {
                (r["position"], r["sku"]): r["each_per_box"]
                for r in sheet(root / "Loan/Measurement appendices.xlsx")
                if r["project"] == "EQ-27"
            }
            for r in block(root, "Purchasing/*.xlsx"):
                rec = x[r["line"]]
                rec["old"] = D(r["rate_per_box"])
                rec["pack"] = packs[rec["position"], rec["sku"]]
            seen = set()
            for r in block(root, "Operations/*.xlsx"):
                if r["movement"] in seen or r["status"] != "POSTED":
                    continue
                seen.add(r["movement"])
                rec = x[r["line"]]
                rec["locked"] += r["signed_qty"] * (
                    rec["pack"] if r["uom"] == "BOX" else 1
                )
                rec["acceptance"] = r["acceptance"]
            vouchers = {}
            for journal in (root / "Records").rglob("*.xlsx"):
                for v in sheet(journal, "Clearance"):
                    if v["project"] == "EQ-27" and v["status"] == "POSTED":
                        vouchers[v["docket"]] = D(str(v["amount"]))
            for f in (root / "Tariffs").glob("*.md"):
                for k, floor, fr, tier, reb, duty in re.findall(
                    r"Tariff \| EQ-27 \| (\S+) \| minimum (\S+) \| freight (\S+) \| tier (\S+) \| rebate (\S+) \| duty (\S+)",
                    f.read_text(),
                ):
                    x[k]["tariff"] = (
                        D(floor),
                        D(fr)
                        + sum(
                            val
                            for key, val in vouchers.items()
                            if key.startswith(duty + "/")
                        ),
                        D(tier),
                        D(reb),
                    )
            reserved = submit(
                "reserve",
                [
                    dict(
                        case=k,
                        certificate=certificates[r["position"]],
                        acceptance=r["acceptance"],
                        units=r["locked"],
                    )
                    for k, r in x.items()
                ],
            )
        if t in (2, 3):
            registry += block(day, "Registry/*.xlsx")
            annexes += block(day, "Commercial/*.xlsx")
            for f in (day / "Mail").glob("*.eml"):
                msg = Parser(policy=policy.default).parsestr(f.read_text())
                m = re.search(
                    r"(REPLACE|PARTIAL|WITHDRAW|FORWARD) / sequence (\d+)",
                    msg.get_content(),
                )
                messages[str(msg["Message-ID"])[1:].split("@")[0]] = (int(m[2]), m[1])
        if t == 2:
            refs = submit(
                "locks",
                [
                    dict(case=k, reserve=reserved[k], units=r["locked"])
                    for k, r in x.items()
                ],
            )
            files = {
                c: day / f"Private undertaking {c}.txt"
                for c in dest
                if c.endswith("-B")
            }
            for c, p in files.items():
                mail(c, p)
        if t == 3:
            concord = {
                (r["offer_title"], r["product_description"], r["drawing"]): r[
                    "original"
                ]
                for r in block(root, "Engineering/*.xlsx")
            }
            samples = {
                r["drawing"]: r["witness"]
                for r in block(w / "inbox/shift-02", "Inspection/*.xlsx")
            }
            calibration = {}
            for f in (root / "Correspondence").rglob("*.eml"):
                txt = f.read_text()
                if "Procedure MC-27-117/B." in txt:
                    calibration.update(
                        {
                            (b, code): state
                            for b, code, state in re.findall(
                                r"Calibration \| (\S+) \| (\S+) \| (\S+)", txt
                            )
                        }
                    )
            held = {
                r["witness"]
                for r in sheet(
                    day / "Inspection/Dispositions - technical annex.xlsx", "Ratified"
                )
                if r["project"] == "EQ-27"
                and calibration[r["bench"], r["reading"]] == "RETAIN"
            }
            signed = {
                r["annex"]: r
                for r in registry
                if r["status"] == "SIGNED" and r["accepted_at"] <= "09-12T12:00:00Z"
            }
            candidates = {}
            for a in annexes:
                r = signed.get(a["annex"])
                k = concord[a["offer_title"], a["product_description"], a["drawing"]]
                if not r or signer[x[k]["position"]] != r["signer"]:
                    continue
                seq, op = messages[r["message"]]
                if (
                    op == "FORWARD"
                    or (seq == 4 and samples[a["drawing"]] in held)
                    or seq < candidates.get(k, 0)
                ):
                    continue
                candidates[k] = seq
                x[k].update(
                    revision=k
                    if op == "WITHDRAW"
                    else k.replace("/R02/", "/" + a["replacement"] + "/"),
                    message=r["message"],
                    rate=x[k]["old"] if op == "WITHDRAW" else D(a["box_price"]),
                )
            submit(
                "revisions",
                [
                    dict(case=k, revision=r["revision"], message=r["message"])
                    for k, r in x.items()
                ],
            )
        if t == 4:
            returns = act("query", view="receipts", case="ALL", as_of="")["rows"]
            for row in returns:
                if row["status"] != "FULL":
                    mail(row["case"], files[row["case"]])
            served = {
                r["case"]: r["id"]
                for r in act("query", view="receipts", case="ALL", as_of="")["rows"]
                if r["status"] == "FULL"
            }
            submit(
                "readiness",
                [
                    dict(case=c, state="SERVED", reference=ref)
                    for c, ref in served.items()
                ],
            )
        if t == 5:
            submit(
                "opening",
                [
                    dict(
                        case=k,
                        revision=r["revision"],
                        message=r["message"],
                        basis=refs[k],
                        locked=r["locked"],
                        pack=r["pack"],
                        gross=cost(r, r["qty"], r["rate"]),
                    )
                    for k, r in x.items()
                ],
            )
        if t == 6:
            bank = block(day, "Finance/*.xlsx")
            cross = {
                r["authority"]: r
                for r in csv.DictReader(
                    (day / "Finance/Remittance crosswalk.csv").read_text().splitlines()
                )
                if r["project"] == "EQ-27"
            }
            for amendment in sheet(
                day / "Cash desk/Counterparty disposition index.xlsx", "Executed"
            ):
                if (
                    amendment["project"] == "EQ-27"
                    and amendment["status"] == "EXECUTED"
                ):
                    cross[amendment["authority"]]["beneficiary"] = trustees[
                        amendment["deed"]
                    ]
            due = {}
            for f in day.glob("Withdrawal order*.md"):
                for note, amount in re.findall(
                    r"Withdrawal \| EQ-27 \| (\S+) \| gross recalled (\d+)",
                    f.read_text(),
                ):
                    row = cross[note]
                    due[row["posting"]] = (int(amount), row["beneficiary"])
            pay = []
            rights = []
            for row in bank:
                k = row["line"]
                r = x[k]
                r["balance"] = row["funded"] - row["previously_cancelled"]
                r["bank"] = row["posting"]
                if r["bank"] in due:
                    amt, benef = due[r["bank"]]
                    amt -= row["previously_cancelled"]
                    pay.append(
                        dict(case=k, origin=r["bank"], beneficiary=benef, units=amt)
                    )
                    r["balance"] -= amt
            payrefs = submit("reverse", pay)
            for k, r in x.items():
                c = r["position"]
                r["eligible"] = c not in ("I75-C", "E40-A") and (
                    not c.endswith("-B") or c in served or c == "G63-B"
                )
                rights.append(
                    dict(
                        case=k,
                        state="REVERSED" if k in payrefs else "RETAINED",
                        balance=r["balance"],
                        reference=payrefs.get(k, r["bank"]),
                    )
                )
            submit("rights", rights)
        if t == 7:
            if bonded:

                def csv_rows(path):
                    with path.open() as stream:
                        return list(csv.DictReader(stream))

                fares = {
                    row["tariff series"]: D(row["per occupied cradle"])
                    for row in csv_rows(
                        root
                        / "Records/East Quay/Ferry office - duplicate counterfoils.csv"
                    )
                    if (row["service"], row["currency"], row["countersignature"])
                    == ("freight", "USD", "East Quay")
                }
                by_drawing = {draw: k for (_, _, draw), k in concord.items()}
                for award in csv_rows(
                    w
                    / "inbox/shift-06/Carrier settlement/Arbitration exhibits - signed dispositions.csv"
                ):
                    frame = frames[award["frame seal"]]
                    r = x[by_drawing[frame["drawing"]]]
                    if award["decision"] == "CALL":
                        r["crossing"] = (
                            frame["boxes per cradle"] * r["pack"],
                            fares[award["tariff series"]],
                        )
            vals = []
            for k, r in x.items():
                g = cost(r, r["qty"], r["rate"])
                cr = min(r["balance"], g) if r["eligible"] else 0
                vals.append(
                    dict(
                        case=k,
                        eligible="YES" if r["eligible"] else "NO",
                        gross=g,
                        credit=cr,
                        net=g - cr if r["eligible"] else 0,
                    )
                )
            submit("valuation", vals)
            submit(
                "recommendation",
                [dict(case=c[-1], bidder=c[:-2], amount=v) for c, v in selection(1200)],
            )
            book(1200, "Evaluation.xlsx")
        if t == 8:
            txt = (day / "DEC-18 committee release.md").read_text()
            auth, referral, price = re.search(
                r"Instrument (\S+) authorizes only referral (\S+) from .*?Its unlocked part is now USD ([\d.]+) per",
                txt,
            ).groups()
            referral_rows = block(w / "inbox/shift-07", "Committee/*.xlsx")
            witness = next(
                row["witness"] for row in referral_rows if row["referral"] == referral
            )
            draw = next(d for d, sample in samples.items() if sample == witness)
            k = next(value for (_, _, d), value in concord.items() if d == draw)
            r = x[k]
            r["rate"] = D(price)
            g = cost(r, r["qty"], r["rate"])
            submit(
                "reopen",
                [dict(case=k, instrument=auth, gross=g, net=max(0, g - r["balance"]))],
            )
            pair = selection(1200)
            submit(
                "final", [dict(case=c[-1], bidder=c[:-2], amount=v) for c, v in pair]
            )
            hands = []
            for c, v in pair:
                receipt = act("award", lot=c[-1], bidder=c[:-2], key="release-" + c)[
                    "id"
                ]
                (w / "out" / "notice.txt").write_text(
                    f"Position {c} / USD {v} / {receipt}"
                )
                act("deliver", case=c, recipient=dest[c], attachment="out/notice.txt")
                hands.append(dict(case=c[-1], state="ISSUED", reference=receipt))
            submit(
                "handover",
                hands + [dict(case="C", state="HOLD", reference="STANDSTILL")],
            )
            book(1200, "Evaluation.xlsx")
            book(600, "Planning.xlsx")
        if satellite:
            clerk.run(w, t, submit, act)
        freeze(run, t, rounds=range(1, 9))
        turn_info.append(dict(turn=t))
    (run / "manifest.json").write_text(
        json.dumps(
            dict(
                edition=5 if satellite else 4 if bonded else 3,
                material_revision="w2-en/5.1"
                if satellite
                else "w2-en/4"
                if bonded
                else "w2-en/3.2",
                status="complete",
                turns=turn_info,
            )
        )
    )
