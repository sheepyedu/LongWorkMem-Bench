"""Read only the business documents, then compare with the separate judge."""

import csv
import re
from collections import Counter, defaultdict

from ..abc.tree import require
from ..common import encode
from ..v3.check import code, one
from ..v7.network import allocate, schedules
from .controls import generate
from .desk import compile_shift, old


def read(s):
    return list(csv.DictReader(s.splitlines()))


def resolve(rows, ap, day):
    selected = [
        x["warrant"]
        for x in rows
        if x["amendment"] == ap
        and x["status"] == "signed"
        and int(x["first_day"]) <= day <= int(x["last_day"])
    ]
    return selected[0] if len(selected) == 1 else None


def registers(files):
    d = defaultdict(dict)
    d["counts"] = Counter()
    d["cost"] = defaultdict(dict)
    d["rate"] = defaultdict(dict)
    d["accounting"] = defaultdict(dict)
    d["profile"] = defaultdict(set)
    d["proposals"] = defaultdict(list)
    for path, body, t in files.values():
        d["counts"].update(
            re.findall(r"\b(?:TR|LG|SL|RC|PL|ST|EN|QC)-[A-F0-9]{9}\b", body)
        )
        if path.startswith("Registration/"):
            d["directions"][t] = read(body)
        elif path.startswith("Accounts/") and path.endswith(".csv"):
            header, tab = body.split("\n", 1)
            if "billing shift" not in header:
                continue
            w = header.split()[-1]
            w = int(w) if w.isdigit() else 0
            for r in read(tab):
                if "transfer" in r:
                    require(r["transfer"] not in d["book"], "duplicate transfer")
                    d["book"][r["transfer"]] = (w, r["account"], r["pouch"])
                elif "scans" in r:
                    d["cost"][r["pouch"]][r["counter"]] = int(r["scans"])
                elif r.get("status", "signed") == "signed" and "cents" in r:
                    d["rate"][w][r["counter"]] = int(r["cents"])
                elif "opening_cents" in r:
                    d["accounting"][w, r["account"]]["opening"] = int(
                        r["opening_cents"]
                    )
                elif "posted_cents" in r:
                    d["accounting"][w, r["account"]]["debit"] = (
                        int(r["posted_cents"]) if r["posted_cents"] != "absent" else 0
                    )
        elif body.startswith("handheld,bay"):
            for r in read(body):
                d["bays"][r["handheld"]] = r["bay"]
        elif body.startswith("document_id,enrollment_id,"):
            for r in read(body):
                d["proposals"][r["intake_id"]].append(r)
        elif body.startswith("document_id,envelope_id,"):
            for r in read(body):
                d["lab"][r["envelope_id"]] = r
        elif "Warrant WT-" in body:
            for ap, wt, en, sl in re.findall(
                r"File (AP-\w+)\. Warrant (WT-\w+) pairs enrollment (EN-\w+) with seal (SL-\w+)",
                body,
            ):
                require((ap, wt) not in d["pair"], "duplicate countersignature")
                d["pair"][ap, wt] = en, sl
        elif "Re RCN-" in body:
            key = one(re.findall("Re (RCN-\\w+)", body))
            d["tickets"][key] = (
                code(body, "AP"),
                int(one(re.findall(r"(?i)\bday (\d+)", body))),
                code(body, "IN"),
            )
            for tr, prior in re.findall(r"(TR-\w+) follows booking (RCN-\w+)", body):
                d["prior"][tr] = prior
        elif "packing slip for TR-" in body:
            for rc, tr in re.findall(
                r"called back on (RC-\w+).*?packing slip for (TR-\w+)", body
            ):
                d["profile"][tr].add(rc)
        elif "carrier_transfer_id" in body or "Transfer TR-" in body:
            for line in body.splitlines():
                if "TR-" in line and "PL-" in line:
                    d["carrier"][code(line, "TR")] = tuple(
                        code(line, p) for p in ["SL", "PL", "LG", "ST", "SP"]
                    )
        elif "plant_tracking_id" in body or "Under envelope QC-" in body:
            for line in body.splitlines():
                if "PL-" in line and "LOT-" in line:
                    d["plant"][code(line, "PL")] = (
                        code(line, "LG"),
                        one(re.findall("LOT-\\d+", line)),
                        code(line, "QC"),
                    )
        elif "Stock account ST-" in body:
            for line in body.splitlines():
                if line.startswith("Stock account ST-"):
                    d["stock"][code(line, "ST")] = list(
                        map(int, re.findall(r" (\d+) ·", line)[:4])
                    )
        elif "dock book for ST-" in body:
            for line in body.splitlines():
                if "dock book for ST-" in line:
                    d["receipt"][code(line, "ST"), code(line, "LG")] = line
    return d


def follow(d, key, w, wt):
    ap, day, attachment = d["tickets"][key]
    en, sl = d["pair"][ap, wt]
    reg = one(
        r
        for r in d["proposals"][attachment]
        if (r["enrollment_id"], r["seal_code"]) == (en, sl)
    )
    tr = reg["transfer_id"]
    seal, pl, lg, st, sp = d["carrier"][tr]
    scan, lot, qc = d["plant"][pl]
    require(
        sl == seal
        and scan == lg == reg["scan_row_id"]
        and d["profile"][tr] == {reg["facility_code"]},
        tr,
    )
    if w in (6, 7, 9):
        require(lg in d["bays"], lg)
    if w == 10:
        require(tr in d["prior"], tr)
    lab = d["lab"][qc]
    assay = int(
        lab["assay_sample_id"] == sp
        and lab["result_status"] == "satisfactory"
        and lab["qualified"] == "yes"
        and lab["acquisition_type"] == "independent original"
    )
    sent, got, destroyed, implanted = d["stock"][st]
    note = d["receipt"][st, lg]
    delta = re.search(r"shows (\d+) more", note)
    received = (
        got + int(delta[1])
        if delta
        else int(one(re.findall(r"signed for (\d+) in all", note)))
    )
    balance = sent - received - destroyed - implanted
    require(balance >= 0, tr)
    t, acct, bag = d["book"][tr]
    rate = d["rate"][0].copy()
    for j in range(6, w + 1):
        rate.update(d["rate"][j])
    prices = d["cost"][bag]
    require(t == w and len(prices) == 12 and set(prices) == set(rate), bag)
    opening = d["accounting"][w, acct]
    gross = opening["opening"] + sum(c * rate[k] for k, c in prices.items())
    return dict(
        route=tr,
        lot=lot,
        assay=assay,
        balance=balance,
        implanted=implanted,
        gross=gross,
        debit=opening["debit"] if w > 6 else 0,
    )


def audit(tree, files, index, history):
    d = registers(files)
    points = {p["object"]: p for p in tree["points"] if "board" in p}
    signals = {
        p["object"]: p["facts"]["finding"]
        for p in tree["points"]
        if p["object"].startswith("LOT-")
    }
    score = Counter()
    fin = generate(index)
    base = schedules(points.values(), fin)
    require(
        len(d["book"]) == len(d["profile"]) == len(d["receipt"]) == 180,
        "candidate coverage",
    )
    require(len(d["bays"]) == 108 and len(d["cost"]) == 180, "missing registration")
    for ref, p in points.items():
        w = p["billing"]
        ap, day, attachment = d["tickets"][ref]
        all_rows = d["directions"][w]
        rows = [x for x in all_rows if x["amendment"] == ap]
        wt = resolve(rows, ap, day)
        expected = p["facts"]
        require(wt == expected["warrant"], ref)
        chosen = follow(d, ref, w, wt)
        require(
            all(v == expected[k] for k, v in chosen.items() if k in expected),
            (ref, chosen),
        )
        proposals = d["proposals"][attachment]
        require(len(proposals) == 3, ref)
        options = [z for a, z in d["pair"] if a == ap]
        require(len(options) == 3, ap)
        # No registration key can be obtained by swapping the
        # warrant prefix with a dispatch or enrollment prefix.
        public_ids = {
            v.split("-", 1)[1]
            for r in proposals
            for v in r.values()
            if re.fullmatch(r"[A-Z]+-[A-F0-9]{9}", v)
        }
        require(not public_ids.intersection(z[3:] for z in options), ap)
        score["prefix_checks"] += len(options)
        require(len({d["pair"][ap, z] for z in options}) == 3, ap)
        paths = {z: follow(d, ref, w, z) for z in options}
        for field in ("lot", "route"):
            require(len({v[field] for v in paths.values()}) == 3, field)
        if w == 10:
            for v in paths.values():
                require(points[d["prior"][v["route"]]]["facts"]["lot"] == v["lot"], ref)
        # Source presence, repeated mentions, and intersections, before
        # historical receipts exist. The directions alone resolve the choice.
        for col in [
            "transfer_id",
            "enrollment_id",
            "seal_code",
            "scan_row_id",
            "facility_code",
        ]:
            require(len({d["counts"][r[col]] for r in proposals}) == 1, (ref, col))
        score["all_three"] += 1
        score["receiving"] += w in (6, 7, 9)
        score["first_row"] += int(chosen["route"] == proposals[0]["transfer_id"])
        score["smallest_id"] += int(
            chosen["route"] == min(r["transfer_id"] for r in proposals)
        )
        score["first_signed"] += int(
            wt == next(r["warrant"] for r in rows if r["status"] == "signed")
        )
        score["latest_start"] += int(
            wt == max(rows, key=lambda r: int(r["first_day"]))["warrant"]
        )
        active = one(x for x in rows if resolve([x], ap, day))
        remaining = [x for x in rows if x != active]
        require(not resolve(remaining, ap, day), ref)
        require(
            not resolve(
                [*rows, {**active, "warrant": next(z for z in options if z != wt)}],
                ap,
                day,
            ),
            ref,
        )
        score["deleted"] += 1
        score["boundary"] += str(day) in [active["first_day"], active["last_day"]]
        require(
            resolve(list(reversed(rows)), ap, day) == wt
            and resolve([x for x in rows if x["status"] == "signed"], ap, day) == wt,
            ref,
        )
        original = allocate(points.values(), fin, base, history, w)
        for z in options:
            if z == wt:
                continue
            alt = resolve([*remaining, dict(active, warrant=z)], ap, day)
            changed = follow(d, ref, w, alt)
            require(
                changed["route"] != chosen["route"] and changed["lot"] != chosen["lot"],
                ref,
            )
            score["reroute"] += 1
            score["fee_change"] += changed["gross"] != chosen["gross"]
            score["balance_change"] += changed["balance"] != chosen["balance"]
            replaced = {
                **p,
                "facts": {
                    **expected,
                    "lot": changed["lot"],
                    "finding": signals[changed["lot"]],
                },
            }
            # All three pouches belong to the same stop. Replace the
            # assignment and recompute all travel quotes for that stop's lot.
            variant = allocate(
                [{**replaced} if k == ref else v for k, v in points.items()],
                fin,
                base,
                history,
                w,
            )
            score["care_change"] += original[ref]["care"] != variant[ref]["care"]
            score["crew_change"] += original[ref]["crew"] != variant[ref]["crew"]
            score["other_crew_change"] += any(
                variant[k]["crew"] != original[k]["crew"] for k in original if k != ref
            )
    return score


if __name__ == "__main__":
    index = old.v1.load()
    tree, files, _ = compile_shift(index, old.archive(index), {}, 11)
    print(encode(audit(tree, files, index, {})).decode())
