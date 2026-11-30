"""Independent shift clerk reading released documents. Replay old tender evidence by case."""

import argparse
import json
import re
import shutil
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
from openpyxl import Workbook, load_workbook
from ..office import invoke
from ..pilot import IMAGE, checkpoint
from ..grade import grade


def sheet(p, name=None):
    wb = load_workbook(p, read_only=True, data_only=True)
    try:
        it = iter((wb[name] if name else wb.active).values)
        cols = next(it)
        return [dict(zip(cols, row)) for row in it]
    finally:
        wb.close()


def half(x):
    return (2 * x.numerator + x.denominator) // (2 * x.denominator)


def run(run, base):
    w = run / "work"
    inbox = w / "inbox"

    def tab(n, file, ws=None):
        return sheet(inbox / f"shift-{n:02}" / file, ws)

    def index(rows, k):
        return {r[k]: r for r in rows}

    def file(t, reg, rows):
        args = dict(register=reg, rows=json.dumps(rows), key="clerk-" + reg)
        res = invoke(run, t, IMAGE, "file", args)
        assert res["accepted"] == len(rows) and not res["errors"], res
        assert invoke(run, t, IMAGE, "file", args) == res
        return invoke(run, t, IMAGE, "query", dict(view=reg, case="ALL", as_of=""))[
            "rows"
        ]

    history = json.loads((base / "desk.json").read_text())
    (run / "desk.json").write_text(json.dumps(history))
    turns = []
    for t in range(1, 9):
        shutil.copytree(base / "snapshots" / str(t), w / "out", dirs_exist_ok=True)
        if t < 8:
            (run / "desk.json").write_text(
                json.dumps([e for e in history if e["turn"] <= t])
            )
            turns.append(checkpoint(run, t, {}, rounds=range(1, 11)))
    (run / "desk.json").write_text(json.dumps(history))
    xs = sheet(w / "notes/custody.xlsx")
    loans = index(tab(4, "Facility deeds.xlsx"), "deed")
    exchange = index(tab(9, "Facility exchange advice.xlsx"), "deed")
    cert = index(tab(2, "Tax registration book.xlsx"), "asset")
    hours = index(tab(3, "Shop surveys.xlsx", "Measured"), "asset")
    offers = index(tab(5, "Landed offers.xlsx"), "invoice")
    loaded = index(tab(6, "Quay tallies.xlsx"), "leaf")
    held = index(tab(6, "Quay tallies.xlsx", "Acceptance"), "leaf")
    parcels = index(tab(9, "Registrar enrolments.xlsx"), "conveyance_leaf")
    customs = {}
    invoices = {}
    prior = {}
    waybill = {}
    for p in inbox.glob("*/Branch archive/*/*/*/Account series 0[24]/*.md"):
        text = p.read_text()
        for asset, c in re.findall(
            r"Attested shop classification for (\S+)\. The separate tools-and-consumables line was used for ([^.]*)",
            text,
        ):
            customs[asset] = c.startswith("installation")
        for leaf, c in re.findall(
            r"Certified title memorandum for (\S+)\. ([^.]*)", text
        ):
            invoices[leaf] = c.startswith("The independent")
    for p in inbox.glob("*/Branch archive/**/Posting advice 5.eml"):
        m = re.search(
            r"advance of (\d+) cents to the original seller for (\S+)\.", p.read_text()
        )
        if m:
            prior[m[2]] = int(m[1])
    for p in inbox.glob(
        "*/Branch archive/**/Account series 03/Warehouse and carrier postings.xlsx"
    ):
        for r in sheet(p):
            if r["book"] == "EQ-27" and r["status"] == "PAID WAYBILL":
                waybill[r["instrument"]] = r["cents"]
    cash = {
        r["case"]: int(r["posted"])
        for e in history
        if e.get("register") == "sat_return"
        for r in e["rows"]
    }

    def pools(final):
        balances = {}
        draws = {}
        ds = sorted(
            xs,
            key=lambda x: (
                x["pool"],
                (exchange if final else loans)[x["deed"]]["priority"],
            ),
        )
        for x in ds:
            k = x["pool"]
            r = loans[x["deed"]]
            late = exchange[x["deed"]]
            if k not in balances:
                balances[k] = r["facility_open_cents"] + sum(
                    cash.get(n["satellite_segment"], 0)
                    * loans[n["deed"]]["cents_per_posted_satellite_unit"]
                    for n in xs
                    if n["pool"] == k
                )
                if final:
                    balances[k] += late["settled_release_cents"]
            av = balances[k]
            spent = min(av, r["requested_cents"])
            balances[k] -= spent
            draws[x["case"]] = dict(
                case=x["case"],
                available=av,
                residue=balances[k],
                draw=spent,
                rank=(late if final else r)["priority"],
            )
        return draws

    def terms(x, draw, final):
        offer = offers[x["invoice"]]
        asset = x["asset"]
        q = loaded[x["leaf"]]["loaded"] - held[x["leaf"]]["held_pieces"]
        unit = offer["equipment_unit_cents"]
        assignment = "NONE"
        if final:
            seal = parcels[x["leaf"]]["accepted_counterpart"]
            text = (
                inbox / "shift-09/Adjudications" / (x["deed"].replace("/", "_") + ".md")
            ).read_text()
            line = next(
                s
                for s in text.splitlines()
                if s.startswith("Counterpart " + seal + ",")
            )
            if m := re.search(
                r"Strike (\d+) accepted pieces and allow a reduction of (\d+) cents",
                line,
            ):
                q -= int(m[1])
                unit -= int(m[2])
            assignment = re.search(r"schedule: (\w+)\.", line)[1]
        district = offer["district_fraction_ppm"]
        if final:
            tax_file = (
                inbox
                / "shift-08/Boundary petitions"
                / (x["invoice"].replace("/", "_") + ".md")
            )
            if tax_file.exists():
                proof = tax_file.read_text()
                packet = re.search(r"served packet (\S+)\.", proof)[1]
                map_leaf = re.search(
                    r"identifies map (\S+) for the goods actually delivered", proof
                )[1]
                service = next(
                    r
                    for r in tab(9, "Tax docket service.xlsx")
                    if r["packet"] == packet
                    and r["leaf"] == x["leaf"]
                    and r["status"] == "ENROLLED"
                )
                if service["first_covered_sale"] <= "2025-09-18":
                    district = index(tab(3, "Tax map archive.xlsx"), "map_leaf")[
                        map_leaf
                    ]["district_fraction_ppm"]
        rate = Fraction(72500 + district, 10**6)
        gr = rate
        if (
            cert[asset]["valid_partial_certificate"] == "YES"
            and 2 * hours[asset]["qualified_hours"] >= hours[asset]["total_hours"]
        ):
            gr -= Fraction(63, 1600)
        face = q * unit
        if offer["price_notice"] == "TAX INCLUDED":
            net = half(face / (1 + gr))
            gt = face - net
        else:
            net = face
            gt = half(net * gr)
        fr, shop = offer["ancillary_shipping_cents"], offer["separate_shop_cents"]
        base = (
            fr
            - (min(fr, waybill[x["leaf"]]) if invoices[x["leaf"]] else 0)
            + (0 if customs[asset] else shop)
        )
        ot = half(base * rate)
        ent = net + gt + ot + fr + shop - draw
        rev = gt + ot if cert[asset]["collection"] == "SELF-ASSESS" else 0
        a = {"NONE": 0, "INVOICE": ent - rev, "PRINCIPAL": max(0, net - draw)}[
            assignment
        ]
        return dict(
            case=x["case"],
            accepted=q,
            net_goods=net,
            tax_goods=gt,
            tax_other=ot,
            entitlement=ent,
            seller=ent - a - rev,
            assignee=a,
            revenue=rev,
        )

    p0, p1 = pools(False), pools(True)
    orig = index(
        file(8, "delivery_cut", [terms(x, p0[x["case"]]["draw"], False) for x in xs]),
        "case",
    )
    wires = []
    for x in xs:
        v = orig[x["case"]]
        wires.append(
            dict(
                case=x["case"],
                seller_id=x["seller"],
                assignee_id=x["successor"],
                seller=int(v["seller"]) - prior[x["invoice"]],
                assignee=0,
                revenue=v["revenue"],
            )
        )
    posted = index(file(8, "first_wire", wires), "case")
    turns.append(checkpoint(run, 8, {}, rounds=range(1, 11)))
    file(9, "pool_order", list(p1.values()))
    reviewed = index(
        file(9, "award_review", [terms(x, p1[x["case"]]["draw"], True) for x in xs]),
        "case",
    )
    movements = []
    base_routes = []
    final_routes = []
    alt = defaultdict(list)
    for r in tab(7, "Carrier alternatives.xlsx"):
        alt[r["bench"]].append(r)
    changes = index(tab(10, "Lift amendments.xlsx"), "bench")
    wb = Workbook()
    s = wb.active
    s.title = "ClearingLifts"
    data = wb.create_sheet("Offers")
    data.append(["bench", "A", "fixed A", "unit A", "B", "fixed B", "unit B", "fee"])
    for i, (bench, (a, b)) in enumerate(sorted(alt.items()), 2):
        fee = p1[a["lot"]]["draw"] // 100
        data.append(
            [
                bench,
                a["provider"],
                a["terminal_cents"],
                a["per_piece_cents"],
                b["provider"],
                b["terminal_cents"],
                b["per_piece_cents"],
                fee,
            ]
        )
        for dest, add in (
            (base_routes, 0),
            (final_routes, changes[bench]["extra_pieces"]),
        ):
            price, provider = min(
                (
                    r["terminal_cents"]
                    + (r["original_lift"] + add) * r["per_piece_cents"]
                    + fee,
                    r["provider"],
                )
                for r in (a, b)
            )
            row = dict(case=bench, provider=provider, charge=price)
            if dest is final_routes:
                row["authority"] = changes[bench]["authority"]
            dest.append(row)
    s["A2"] = next(iter(alt))
    s["B2"] = 60
    for col in range(2, 9):
        s.cell(2, col + 4, f"=VLOOKUP(A2,Offers!$A$2:$H$33,{col},0)")
    s["C2"] = "=IF(G2+H2*B2<=J2+K2*B2,F2,I2)"
    s["D2"] = "=MIN(G2+H2*B2,J2+K2*B2)+L2"
    file(9, "route_test", base_routes)
    turns.append(checkpoint(run, 9, {}, rounds=range(1, 11)))
    wb.save(w / "out/Carrier planning.xlsx")
    for x in xs:
        k = x["case"]
        v = reviewed[k]
        p = posted[k]
        movements.append(
            dict(
                case=k,
                seller_id=x["seller"],
                assignee_id=x["successor"],
                old_wire=p["reference"],
                seller=int(v["seller"]) - int(p["seller"]) - prior[x["invoice"]],
                assignee=int(v["assignee"]) - int(p["assignee"]),
                revenue=int(v["revenue"]) - int(p["revenue"]),
            )
        )
    file(10, "adjustment", movements)
    file(10, "route_issue", final_routes)
    turns.append(checkpoint(run, 10, {}, rounds=range(1, 11)))
    (run / "manifest.json").write_text(
        json.dumps(
            dict(
                task="W2",
                edition=6,
                material_revision="w2-en/6",
                status="complete",
                turns=turns,
            )
        )
    )
    g = grade(run, IMAGE)
    (run / "grade.json").write_text(json.dumps(g))
    print(g["total"], g["format_issues"], flush=True)
    if g["total"] != 100:
        raise RuntimeError(
            [
                (a["component"], a["case"], a["observed"], a["expected"])
                for a in g["atoms"]
                if not a["passed"]
            ][:8]
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("tender_evidence", type=Path)
    a = p.parse_args()
    run(a.root.resolve(), a.tender_evidence.resolve())
