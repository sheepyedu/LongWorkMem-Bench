"""Independent controller calculations using Decimal and source documents only."""

import csv
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path


def primary(work, t):
    tables = {}
    for folder in sorted((work / "inbox").glob("R*")):
        if int(folder.name[1:]) > t:
            continue
        for p in (folder / "clearing bank").glob("*.csv"):
            with p.open() as f:
                tables[p.stem] = {
                    next(iter(row.values())): row for row in csv.DictReader(f)
                }
    decisions = {}
    for name in ("Transfer execution certificates", "Terminal execution certificates"):
        for folio, certificate in tables.get(name, {}).items():
            copy = certificate["engrossed_copy"]
            documents = list(
                (work / "inbox").glob(f"R*/legal correspondence/{copy}.eml")
            )
            if len(documents) != 1:
                raise ValueError("Missing executed copy " + copy)
            body = documents[0].read_text()
            if folio not in body.splitlines()[2]:
                raise ValueError("Unknown variation folio")
            asset = body.split("assembly ", 1)[1].split()[0].rstrip(".,")
            case = decisions.setdefault(asset, {})
            if name.startswith("Transfer"):
                case["delta"] = int(body.split("add USD ", 1)[1].split()[0])
            else:
                case["member"] = (
                    body.split("For the final allocation only, ", 1)[1].split()[0]
                    == "reinstate"
                )
    tables["Legal resolutions"] = decisions
    return tables


def dollars(v):
    return int(v.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def values(tables, latest=False):
    keyed = lambda title, key: tables.get(title, {}).get(key, {})
    assets = {
        m["case"]: m["assembly"] for m in tables["Forward clearance master"].values()
    }
    decisions = tables["Legal resolutions"]
    shares = [{}, {}]
    for group, pool in tables.get("Pool assessment minutes", {}).items():
        for index in range(2):
            mem = {
                k: int(m["weight"])
                for k, m in tables["Adjustment member register"].items()
                if m["tranche"] == group
                and (
                    not index
                    or keyed("Close-out cancellation notices", k).get("status")
                    != "membership rescinded"
                    or decisions.get(assets[k], {}).get("member")
                )
            }
            raw = {
                k: Decimal(pool["total_usd"]) * w / sum(mem.values())
                for k, w in mem.items()
            }
            leftover = int(pool["total_usd"]) - sum(int(x) for x in raw.values())
            winners = sorted(mem, key=lambda k: (int(raw[k]) - raw[k], k))[:leftover]
            shares[index].update(
                {k: int(v) + int(k in winners) for k, v in raw.items()}
            )
    result = {}
    for master in tables["Forward clearance master"].values():
        k = master["case"]
        inst = master["instrument"]
        rate = keyed("Original guarantee schedule", inst)
        pl = keyed("Manufacturing traveller", master["assembly"])
        initial = keyed("Executed plant riders", inst)
        amend = keyed("Supplementary warrants", inst)
        hist = keyed("Historical payment advices", k)
        tr = keyed("Creditor novations", master["assignment"])
        old = hist["historical_payee"]
        successor = (
            tr.get("prospective_holder", old)
            if tr.get("scope") == "executed future increases"
            else old
        )
        duties = []
        for phase in (0, 1):
            face = Decimal(rate["face_usd"]) + (
                int(amend.get("face_delta_usd", 0))
                + decisions.get(master["assembly"], {}).get("delta", 0)
                if phase
                else 0
            )
            check = (
                amend.get("substituted_inspection")
                if phase and amend.get("substitution") == "executed"
                else initial.get("inspection_issue")
            )
            entitled = (
                initial.get("release_version"),
                initial.get("authorised_works"),
                initial.get("service_issue"),
                check,
            ) == (
                pl["installed_version"],
                pl["works"],
                keyed("Bailiff service journal", k).get("served_issue"),
                pl["later_shop_survey"] if latest else pl["inspection_version"],
            )
            exposed = (
                dollars(face * Decimal(rate["mixed_exposed_bps"]) / 10000)
                if entitled
                else face
            )
            duties.append(
                dollars(Decimal(exposed) * Decimal(rate["ordinary_bps"]) / 10000)
                + dollars((face - exposed) * Decimal(rate["protected_bps"]) / 10000)
            )
        note = keyed("Debt register", k)
        net = keyed("Master netting confirmations", k)
        allowed = bool(
            note
            and net
            and int(note["maturity_desk"]) <= 8
            and note["creditor"] == successor
            and [note[q] for q in ("company", "bank", "agreement")]
            == [net[q] for q in ("debtor", "custodian", "agreement")]
        )
        result[k] = dict(
            old=old,
            new=successor,
            first=duties[0],
            revised=duties[1],
            second=duties[1] + shares[0].get(k, 0),
            third=duties[1]
            + shares[1].get(k, 0)
            - int(
                keyed("Close-out cancellation notices", k).get(
                    "personal_allowance_usd", 0
                )
            )
            + int(net.get("final_cash_call_usd", 0)),
            offset=int(note["face_usd"]) if allowed else 0,
            open_cash=int(hist["cash_usd"]),
            open_pending=int(hist["in_flight_usd"]),
            key=keyed("Courier verification docket", k).get("release_key"),
            pool=master["pool"],
            family=master["family"],
        )
    return result


def due(row, phase, opening):
    original, successor = row["old"], row["new"]
    total = row[("first", "second", "third")[phase - 1]]
    if phase == 1 or original == successor:
        return {original: total}
    incumbent = min(total, opening.get(original, 0))
    return {original: incumbent, successor: total - incumbent}


def account_book(events):
    book = defaultdict(lambda: defaultdict(int))
    detail = defaultdict(
        lambda: dict(pending=0, offset_usd=0, handling_usd=0, collection_fee_usd=0)
    )
    for e in events:
        if "case" not in e:
            continue
        k = e["case"]
        r = detail[k]
        if "change" in e:
            book[k][e["account"]] += e["change"]
        for field, source in (
            ("pending", "pending_change"),
            ("offset_usd", "offset"),
            ("handling_usd", "handling"),
            ("collection_fee_usd", "late_fee"),
        ):
            r[field] += e.get(source, 0)
    return book, detail


def bridge(events):
    book, detail = account_book(events)
    return {
        k: dict(
            case=k,
            balances={a: v for a, v in b.items() if v},
            **{f: v for f, v in detail[k].items() if f != "pending"},
        )
        for k, b in book.items()
    }
