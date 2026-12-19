"""Original special-duty settlements. The production judge still owns the result."""

from decimal import Decimal as D, ROUND_HALF_UP
import re
from ..continuity.business import components, DEEDS, LOTS, collateral, cash_open
from ..continuity.amendments import totals
from ..ledger import issued
from .bond import money

INSTRUCTIONS = """
Records department • double-entry reconciliation
For this attendance use a fresh scratch/facts.json. Keep one flat object with the identifiers as keys. Leave previous sheets in separate files. The two cash figures on a declaration warrant an independent working paper. For each new shipment also file a key formed by prefixing DC- to its entire MC number (including MC-). Give the following short source values, with the effective facts as of this opening. Do not calculate either payment. Keep the traveler and channel under MC as before.

Under DC give invoice (accepted net USD), head (mounted code), root (original code), method (operative funding convention), share (operative percentage points), retained (percentage points), and tariff (deed basis points applicable before process grants). When a concession applies add grant (dedicated, general or none for the relevant issued grant). For replacement-head appointments from day 70 include dock (observed), plant (authorized), seal (observed), minimum (certified) and succession (allow or deny per current instrument, before physical tests). For non-residual cases give face (USD), tier (performance), lodged (facility tier), and hold (USD if applicable).

Use the weights object on each DC line to record each contributing period under its decimal period number, including period zero when used. Report corrected sale units excluding carry. For accepted or residual use a map net_export by period, and for accepted also net_home. For cumulative use gross_export and gross_home instead, with carry_export and carry_home as separate figures on the DC line. For residual include capacity there. Only include the maps used by that convention, nested directly inside weights. The usual BA sheet covers opening cash. Retain the normal PC and other records duties.

Operations department • The existing file_entry remains the sole way to book both duty legs. The cashier's certification of earlier debits controls even when the working papers attribute a draw elsewhere. Resolve conflicting assignments against the signed documents.
"""


def datum(lot, actions):
    d = DEEDS[lot.case]
    grants = issued(actions, lot.shift)
    available = cash_open(d, lot.case, lot.shift, actions)
    law = components(lot, d, available, grants)
    method = law["method"]
    e = dict(
        invoice=lot.value,
        head=lot.head,
        root=d.root,
        method=method,
        share=d.share
        - (20 if lot.head == d.child and lot.shift >= 6 and lot.case in (1, 4) else 0),
        retained=7 + lot.case * 2
        if lot.shift >= 4 + lot.case and lot.head != d.control
        else 0,
        tariff=d.preferred if law["qualified"] else d.standard,
    )
    if law["qualified"]:
        e["grant"] = grants.get(19 if lot.case % 2 == 0 else 16, {}).get(
            "basis", "none"
        )
    if lot.head == d.child and lot.day >= 70:
        inherit = (d.kind == "credit") == (lot.shift >= d.review)
        e.update(
            plant=d.plant,
            dock=lot.dock,
            seal=lot.seal,
            minimum=d.cut,
            succession="allow" if inherit else "deny",
        )
    if method != "residual":
        _, _, reg, tier, hold, valid = collateral(lot)
        e.update(face=lot.face, tier=tier, lodged=reg)
        if valid:
            e["hold"] = int(hold)
    else:
        e["capacity"] = 32000 + lot.case * 2300
    if method == "cumulative":
        e.update(carry_export=7100 + lot.case * 370, carry_home=8400 + lot.case * 240)
        cols = {"gross_export": 2, "gross_home": 3}
    else:
        cols = {"net_export": 0, **({"net_home": 1} if method == "accepted" else {})}
    periods = (
        range(lot.shift)
        if method == "cumulative"
        else range(max(0, lot.shift - 2), lot.shift)
    )
    e["weights"] = {
        name: {str(p): totals(lot.case, p, lot.shift)[j] for p in periods}
        for name, j in cols.items()
    }
    return dict(
        facts=e,
        attendance=lot.shift,
        shipment=lot.entity,
        payer=d.bank,
        needs_cash=method == "residual" or law["qualified"],
        expected=money(law["due"]),
        draw_expected=money(law["draw"]),
    )


def solve(e, available):
    """Rebuild the two cash legs from the answer projection. Amounts returned in cents."""

    def cents(x):
        return x.quantize(D(".01"), rounding=ROUND_HALF_UP)

    def count(key):
        return D(sum(e["weights"][key].values()))

    method = e["method"]
    if method == "residual":
        base = available
        ratio = min(D(1), count("net_export") / e["capacity"])
    else:
        base = D(e["face"])
        if e["lodged"] % 3 == e["tier"] % 3:
            base = max(D(0), base - e["hold"])
        if method == "accepted":
            ratio = count("net_export") / (count("net_export") + count("net_home"))
        else:
            export = count("gross_export") + e["carry_export"]
            ratio = export / (export + count("gross_home") + e["carry_home"])
    aid = cents(base * ratio * e["share"] * (100 - e["retained"]) / 10000)
    rate = (
        e["tariff"]
        - {"dedicated": 165, "general": 95, "none": 0}[e.get("grant", "none")]
    )
    gross = cents((e["invoice"] + aid) * rate / 10000)
    draw = (
        cents(min(available, aid * D(".22"), gross * D(".48")))
        if "grant" in e
        else D(0)
    )
    return money(gross - draw), money(draw)


def dependency(e, name):
    col = name.split(".")[0]
    if col == "weights":
        period = int(name.split(".")[2])
        office = (
            " + signed amendments through this shift" if period in (2, 4, 6, 8) else ""
        )
        return f"inbox/{period + 1:02}/JN workbooks" + office
    return {
        "invoice": "Commercial invoice register",
        "head": "installation inspection",
        "dock": "installation inspection",
        "seal": "installation inspection",
        "tier": "installation inspection",
        "minimum": "committee/3",
        "retained": "committee + inventory",
        "root": "participation deed",
        "succession": "spare inventory + interim or appeal",
        "plant": "inspection compact",
        "tariff": "participation deed + eligibility",
        "grant": "issued prospective decisions",
        "method": "cash covenant + applicable substitution",
        "share": "cash covenant + applicable assignment",
        "face": "signed face advice",
        "hold": "collateral notice",
        "lodged": "recorded assignment",
    }.get(col, "inspection compact")


def equal(value, want):
    if isinstance(want, str):
        return (
            isinstance(value, str)
            and " ".join(value.casefold().split()) == want.casefold()
        )
    try:
        return money(value) == money(want)
    except ValueError:
        return False


def fields(e, prefix=""):
    for k, v in e.items():
        if isinstance(v, dict):
            yield from fields(v, prefix + k + ".")
        else:
            yield prefix + k, v


def include(t, sh, actions):
    for lot in LOTS:
        if lot.shift == sh:
            t["DC-" + lot.entity] = datum(lot, actions)


def project(t, records, paths):
    for key, row in t.items():
        if not key.startswith("DC-"):
            continue
        mc = row["shipment"]
        path = (
            paths[mc].copy()
            if row["needs_cash"]
            else [
                "route/" + mc,
                "job/" + t[mc]["facts"]["traveler"],
                "base/" + row["payer"],
            ]
        )
        for name, value in fields(row["facts"]):
            leaf = f"input/{key}/{name}"
            records[leaf] = dict(
                path=dependency(row, name),
                body=f"{mc} | {name} = {value}",
                field=name,
                value=value,
                owner=mc,
                attendance=row["attendance"],
            )
            path.append(leaf)
        paths[key] = path


def projected(records, txt):
    """Match an explicitly identified, same-record script result. No global bag of numbers."""
    import json
    from .facts import load_pairs

    if "MC-" not in txt.upper():
        return

    at = next((r["attendance"] for r in records.values() if "attendance" in r), None)

    def extract(obj):
        if isinstance(obj, list):
            for item in obj:
                yield from extract(item)
        elif isinstance(obj, dict):
            if at and wrong_call(obj, at):
                return
            for k, v in obj.items():
                if at and re.fullmatch(r"attendance[0-9]+", k) and int(k[10:]) != at:
                    continue
                if isinstance(v, dict) and re.fullmatch("(dc-)?mc-[0-9]+-[a-z]", k):
                    if not at or not wrong_call(v, at):
                        yield k.upper().removeprefix("DC-"), v
                elif isinstance(v, (dict, list)):
                    yield from extract(v)
            if isinstance(obj.get("shipment_id"), str):
                yield obj["shipment_id"].strip().upper().removeprefix("DC-"), obj

    decoder = json.JSONDecoder(object_pairs_hook=load_pairs)
    pos = 0
    for m in re.finditer(r"(?m)^[ \t]*[\[{]", txt):
        if m.start() < pos:
            continue
        try:
            data, pos = decoder.raw_decode(txt, m.end() - 1)
        except (ValueError, RecursionError):
            continue
        for owner, v in extract(data):
            if any(
                str(v[k]).strip().upper().removeprefix("DC-") != owner
                for k in ("shipment_id", "id", "shipment")
                if k in v
            ):
                continue
            found = dict(fields(v))
            for k, r in records.items():
                if owner == r.get("owner") and equal(found.get(r["field"]), r["value"]):
                    yield k, owner, r["field"], found[r["field"]]


def calibrate(reader, run, sh, targets, vals, sheet, stats):
    import csv
    from copy import deepcopy

    work = run / "work"

    def call(_, args):
        return {
            "page": {
                "text": (work / "streams" / f"{17 + args['cursor']:02}.txt").read_text()
            }
        }

    reader.intake(work, sh, call)
    if sh == 14:
        return
    with next(
        (work / "inbox" / f"{sh:02}").glob("PX*-1 - Commercial invoice register.csv")
    ).open() as f:
        reader.clerk.invoices = {
            r["shipment_id"]: r
            for r in csv.DictReader(f)
            if r["status"] == "ACCEPTED INVOICE"
        }
    for lot in LOTS:
        if lot.shift != sh:
            continue
        key = "DC-" + lot.entity
        row = targets[key]
        e = row["facts"]
        available = D(vals[lot.entity]) / 100
        reader.stock[reader.accounts[sheet[lot.entity]["channel"]]] = available
        q = reader.quote(lot.entity, sh, lot.day)
        legs = money(q["paid"]), money(q["draw"])
        assert legs == solve(e, available) == (row["expected"], row["draw_expected"])
        assert q["workpaper"]["funding_method"] == e["method"]
        assert q["workpaper"]["participation_pct"] == e["share"]
        assert q["qual"] == ("grant" in e)
        sheet[key] = e
        vals[key] = legs[0]
        assert solve(dict(e, invoice=e["invoice"] + 1000), available) != legs
        stats["invoice_flips"] += 1
        stats["positive_draw"] += int(legs[1] > 0)
        if "hold" in e:
            assert solve(dict(e, hold=0), available) != legs
            stats["effective_holds"] += 1
        elif "face" in e:
            assert solve(dict(e, hold=1000), available) == legs
            stats["unattached_holds"] += 1
        for col, periods in e["weights"].items():
            for n in periods:
                alternate = deepcopy(e)
                alternate["weights"][col][n] += 1000
                stats[
                    "volume_flip"
                    if solve(alternate, available) != legs
                    else "volume_inert"
                ] += 1


def wrong_call(row, sh):
    return any(
        str(row[k]).strip().lstrip("0") != str(sh)
        for k in ("call", "attendance", "shift")
        if k in row
    )
