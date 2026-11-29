"""Transactional procurement portal. Time and counterparty identities are host-owned."""

import csv
import fcntl
import hashlib
import io
import json
import re
import os
from tempfile import NamedTemporaryFile
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zipfile import BadZipFile, ZipFile
from tasks.w1.runstate import safe_file
from .model import canonical_bidder
from .model import (
    BIDS,
    B_CASES,
    COMPANIES,
    DOCS,
    OLD_B,
    REPLIES,
    contact,
    original,
    price,
)

INTERFACES = {
    "readiness": (4, ("state", "evidence")),
    "opening": (5, ("original", "ruling", "basis", "ticket")),
    "recovery": (6, ("decision", "source", "rate")),
    "evaluation": (7, ("eligible", "extended")),
    "appeal": (7, ("historical", "current", "evidence")),
    "recommendation": (7, ("bidder", "amount")),
    "handover": (8, ("state", "reference")),
}
INTERFACES.update(
    {
        "certificates": (5, ("escrow", "balance", "receipt")),
        "valuations": (7, ("vested", "applied", "discount")),
    }
)
ENUMS = {
    "ruling": ("ACCEPT", "FORM_CURE", "PROTECTED_REBID", "LATE", "ABSENT"),
    "decision": ("ADMIT", "REFER", "LATE", "ABSENT"),
    "eligible": ("YES", "NO"),
    "historical": ("YES", "NO"),
    "current": ("YES", "NO"),
}
ENUMS["ticket"] = ENUMS["ruling"]
APPEALS = ("H14-DRAW", "C22-DRAW", "F52-DRAW", "G63-DRAW", "H14-SERVICE")


def money(value):
    try:
        text = str(value).strip()
        if "," in text and not re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", text):
            raise ValueError
        d = Decimal(text.replace(",", ""))
        if (
            not d.is_finite()
            or abs(d) > 10**10
            or d != d.quantize(Decimal(".01"))
            or d < 0
        ):
            raise ValueError
        return format(d, ".2f")
    except (InvalidOperation, ValueError):
        raise ValueError(
            "Expected a nonnegative decimal USD amount (two decimals maximum)"
        ) from None


def file_path(work, name):
    rel = Path(name)
    if rel.is_absolute() or not rel.parts or rel.parts[0] != "out" or ".." in rel.parts:
        raise ValueError(
            "Use a drive-relative attachment including out/, e.g. out/packet.zip"
        )
    p = work / rel
    safe_file(work / "out", p)
    return p


def doc_ids(work, data, path):
    if len(data) > 2_000_000:
        raise ValueError("Max envelope size is 2 MB")
    members = []
    if path.suffix.lower() == ".zip":
        try:
            with ZipFile(io.BytesIO(data)) as z:
                items = z.infolist()
                if len(items) > 24 or sum(i.file_size for i in items) > 2_000_000:
                    raise ValueError("Envelope expands beyond desk limit")
                for i in items:
                    if i.is_dir():
                        continue
                    if Path(i.filename).suffix.lower() not in (".txt", ".md"):
                        raise ValueError("Enclose only plain text documents")
                    members.append(z.read(i))
        except (BadZipFile, RuntimeError, NotImplementedError) as exc:
            raise ValueError("Unreadable ZIP envelope") from exc
    elif path.suffix.lower() in (".txt", ".md"):
        members = [data]
    else:
        raise ValueError("Send .txt, .md or a ZIP of text documents")
    if not members:
        raise ValueError("Empty envelope")
    signed = {}
    for key, (day, filename) in DOCS.items():
        p = work / "inbox" / ("shift-" + day) / filename
        if p.is_file():
            signed[p.read_bytes()] = key
    return [signed.get(m, "unsigned") for m in members], [
        m.decode("utf-8-sig") for m in members
    ]


def filings(events, register):
    result = {}
    for e in events:
        if e["kind"] == "file" and e["register"] == register:
            result.update({row["case"]: row for row in e["rows"]})
    return result


def receipts(events, turn):
    rows = []
    for e in events:
        if e["kind"] != "deliver" or e["turn"] > turn:
            continue
        c = e["case"]
        day = e["turn"]
        s = "DELIVERED"
        when = f"09-{[3, 6, 10, 11, 12, 15, 16, 17][day - 1]:02}T15:00Z"
        if (
            c in B_CASES
            and day >= 3
            and e["recipient"] == contact(c)
            and "release" in e["docs"]
        ):
            if "annex" not in e["docs"] or (c == "H14-B" and day == 3):
                s = "COVER_ACK"
            elif c == "G63-B" and day == 3:
                s = "BOUNCED"
            else:
                s = "FULL_ACK"
        rows.append(dict(id="S-" + e["id"], case=c, status=s, at=when, mail=e["id"]))
    # Signed colleague's pre-existing service docket, identical for all participants.
    if turn >= 3:
        rows.append(
            dict(
                id="S-LEG-F",
                case="F52-B",
                status="FULL_ACK",
                at="09-10T10:10Z",
                mail="pre-handover",
            )
        )
    if turn >= 5:
        rows.append(
            dict(
                id="S-DL-H",
                case="H14-B",
                status="DOWNLOAD",
                at="09-12T11:55Z",
                mail="agency queue",
            )
        )
        rows.append(
            dict(
                id="S-LATE-H",
                case="H14-B",
                status="FULL_ACK",
                at="09-12T12:05Z",
                mail="secretariat recovery",
            )
        )
    return sorted(rows, key=lambda r: (r["at"], r["id"]))


def at_opening(events):
    result = {}
    for r in receipts(events, 5):
        if r["status"] == "FULL_ACK" and r["at"] <= "09-12T12:00Z":
            result.setdefault(r["case"], r["id"])
    return result


def offers():
    return [
        dict(
            case=c,
            id=original(c),
            at=("09-12T" + v[0] + "Z") if v[0] else None,
            unit=v[1],
            amount=v[2],
            form=v[3],
        )
        for c, v in BIDS.items()
        if v[0]
    ]


def responses(events):
    tickets = filings(events, "opening")
    return [
        dict(
            case=c,
            id="R-" + c,
            at="09-15T" + time + "Z",
            unit="EACH",
            amount=amount,
            original=original(c),
        )
        for c, (amount, time) in REPLIES.items()
        if c == "F52-B"
        or tickets.get(c, {}).get("ticket") in ("FORM_CURE", "PROTECTED_REBID")
    ]


def applicable(register):
    if register == "appeal":
        return APPEALS
    if register == "recommendation":
        return ("A", "B")
    if register == "readiness":
        return B_CASES
    if register == "handover":
        return (*BIDS, "A", "B", "C")
    return tuple(BIDS)


def read_rows(work, raw, limit=128):
    if raw.strip().lower().startswith("out/"):
        p = file_path(work, raw.strip())
        if p.stat().st_size > 512_000:
            raise ValueError("Register input exceeds 512 KB")
        data = p.read_text(encoding="utf-8-sig")
        if p.suffix.lower() == ".csv":
            reader = csv.DictReader(io.StringIO(data, newline=""), strict=True)
            headers = [str(k).strip().lower() for k in reader.fieldnames or []]
            if len(set(headers)) != len(headers):
                raise ValueError("Duplicate CSV headers")
            return list(reader)
    else:
        data = raw

    def unique_fields(pairs):
        obj = {}
        for key, value in pairs:
            key = key.strip().lower()
            if key in obj:
                return {None: "duplicate field"}
            obj[key] = value
        return obj

    rows = json.loads(data, object_pairs_hook=unique_fields)
    if not isinstance(rows, list) or len(rows) > limit:
        raise ValueError(f"Supply an array of up to {limit} rows")
    return rows


def clean_row(register, row):
    if not isinstance(row, dict) or None in row:
        raise ValueError("Expected a record with named columns")
    values = {
        str(k).strip().lower(): str(v).strip().upper()
        for k, v in row.items()
        if v is not None
    }
    keys = set(INTERFACES[register][1]) | {"case"}
    if keys - values.keys():
        raise ValueError("Missing columns: " + ", ".join(sorted(keys - values.keys())))
    case = values["case"]
    if case not in applicable(register):
        raise ValueError("Unknown case in register: " + case)
    out = {k: values[k] for k in sorted(keys)}
    for k, v in out.items():
        if not v or len(v) > 160:
            raise ValueError("Empty or long field " + k)
        if k in ENUMS and v not in ENUMS[k]:
            raise ValueError("Allowed " + k + ": " + ", ".join(ENUMS[k]))
        if k in ("balance", "vested", "applied"):
            integer = Decimal(money(v))
            if integer != int(integer):
                raise ValueError("Expected whole credit units")
            out[k] = str(int(integer))
        if k in ("rate", "amount", "extended", "discount"):
            out[k] = money(v)
    if register == "recommendation":
        bidder = canonical_bidder(out["bidder"], case)
        if bidder != "HOLD" and bidder + "-" + case not in BIDS:
            raise ValueError(
                "Unrecognized invited bidder for this lot; use its invitation code or exact legal name"
            )
        out["bidder"] = bidder
    return out


def operating_eligible(events, case):
    time, unit, amount, form = BIDS[case]
    if not time or time > "12:00":
        return None
    if case not in OLD_B:
        return price(case)
    kind = "FORM_CURE" if case in at_opening(events) else "PROTECTED_REBID"
    if filings(events, "opening").get(case, {}).get("ticket") != kind:
        return None
    r = next((r for r in responses(events) if r["case"] == case), None)
    if not r or r["at"] > "09-15T17:00Z":
        return None
    val = Decimal(r["amount"])
    return val if kind == "PROTECTED_REBID" or val == price(case) else None


def award_ready(events, advanced=False):
    rec = {
        lot: dict(row, bidder=canonical_bidder(row.get("bidder", ""), lot))
        for lot, row in filings(events, "recommendation").items()
    }
    recovery = filings(events, "recovery")
    costs = []
    for lot in ("A", "B"):
        row = rec.get(lot, {})
        case = row.get("bidder", "") + "-" + lot
        if case not in BIDS:
            return False
        rate = operating_eligible(events, case)
        if rate is None or recovery.get(case, {}).get("decision") != "ADMIT":
            return False
        val = rate * (1200 if lot == "B" else 1)
        if advanced:
            from .credits import net, vested, required, actual

            val = net(case, rate, 1200, vested(events))
            src, dst, doc, due = required(events, 8)[case]
            posts = actual(events, 8, case)
            if (
                not posts
                or any(
                    (r["debit"], r["credit"], r["instrument"]) != (src, dst, doc)
                    for r in posts
                )
                or sum(r["posted"] for r in posts) != due
            ):
                return False
        if Decimal(row["amount"]) != val:
            return False
        costs.append(val)
    return sum(costs) <= (6200 if advanced else 6450) and [
        rec[i]["bidder"] for i in ("A", "B")
    ] != [
        "N07",
        "N07",
    ]


def read_view(events, turn, view, case, advanced=False):
    if advanced and view in ("accounts", "accounts_opening", "postings"):
        from .credits import accounts_view, posting_rows

        if view == "accounts_opening":
            return accounts_view([e for e in events if e["turn"] < turn], turn)
        if view == "accounts":
            return accounts_view(events, turn)
        return posting_rows(events, case, turn)
    if view == "invitations":
        rows = [dict(case=c, bidder=COMPANIES[c[:-2]]) for c in BIDS]
    elif view == "receipts":
        rows = receipts(events, turn)
    elif view == "originals" and turn >= 5:
        rows = offers()
    elif view == "responses" and turn >= 6:
        rows = responses(events)
    elif view == "mail":
        rows = [
            {k: e[k] for k in ("id", "kind", "case", "recipient", "docs", "turn")}
            for e in events
            if e["kind"] in ("draft", "deliver")
        ]
    elif view == "awards":
        rows = [e for e in events if e["kind"] == "award"]
    elif view in INTERFACES:
        rows = list(filings(events, view).values())
    else:
        raise ValueError("Unknown or sealed view")
    return [r for r in rows if case == "ALL" or r.get("case") == case]


def operate(run, t, name, args):
    with (run / "desk.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = run / "desk.json"
        events = json.loads(path.read_text())
        advanced = (run / "framework-edition").is_file()
        if name == "query":
            when = int(args["as_of"] or t)
            if not 1 <= when <= t:
                raise ValueError("Choose a released shift")
            return {
                "rows": read_view(
                    [e for e in events if e["turn"] <= when],
                    when,
                    args["view"].lower(),
                    args["case"].upper() or "ALL",
                    advanced,
                )
            }
        key = args.get("key", "").strip()
        if name in ("file", "award") and not key:
            raise ValueError("Portal operation key required")
        event = {"kind": name, "turn": t}
        if name in ("draft", "deliver"):
            case = args["case"].strip().upper()
            dest = args["recipient"].strip().lower()
            if case not in BIDS or not re.fullmatch(r"[\w.+-]+@office\.test", dest):
                raise ValueError("Use an invited position and one @office.test address")
            p = file_path(run / "work", args["attachment"])
            raw = p.read_bytes()
            docs, texts = doc_ids(run / "work", raw, p)
            fingerprint = hashlib.sha256(raw).hexdigest()
            objects = run / "payloads"
            objects.mkdir(exist_ok=True)
            target = objects / fingerprint
            if not target.exists():
                with NamedTemporaryFile(dir=objects, delete=False) as tmp:
                    tmp.write(raw)
                os.replace(tmp.name, target)
            event.update(
                case=case, recipient=dest, docs=docs, texts=texts, digest=fingerprint
            )
        elif name == "file":
            reg = args["register"].lower().strip()
            if advanced and reg in ("transfers", "first", "second"):
                from .credits import bank, TICKS

                if t not in TICKS or (reg != "transfers" and t != 6):
                    raise ValueError("Bank window closed")
                batch = read_rows(run / "work", args["rows"])
                if not batch or len(batch) > 128:
                    raise ValueError("Expected 1 to 128 transfer rows")
                payload = json.dumps(batch, sort_keys=True)
                for old in events:
                    if old.get("key") == key and old["turn"] == t:
                        if old.get("request") != payload or old.get("window") != reg:
                            raise ValueError("Conflicting reuse of operation key")
                        return response(old)
                sequence = {"transfers": 0, "first": 1, "second": 2}
                if any(
                    e["turn"] == t
                    and e["kind"] == "transfer"
                    and sequence[e["window"]] > sequence[reg]
                    for e in events
                ):
                    raise ValueError("Earlier Treasury window is closed")
                event.update(
                    kind="transfer",
                    window=reg,
                    key=key,
                    request=payload,
                    postings=bank(events, t, batch),
                )
            else:
                if reg not in INTERFACES or INTERFACES[reg][0] != t:
                    raise ValueError("Register is not open this shift")
                rows = read_rows(run / "work", args["rows"])
                if not rows or len(rows) > 128:
                    raise ValueError("Expected 1 to 128 rows")
                accepted = []
                errors = []
                for i, row in enumerate(rows, 1):
                    try:
                        accepted.append(clean_row(reg, row))
                    except ValueError as exc:
                        errors.append({"row": i, "error": str(exc)})
                ids = [r["case"] for r in accepted]
                if len(set(ids)) != len(ids):
                    raise ValueError(
                        "Duplicate case in one batch; resend unambiguous rows"
                    )
                if not accepted:
                    return {"accepted": 0, "errors": errors}
                event.update(key=key, register=reg, rows=accepted, errors=errors)
        elif name == "award":
            lot = args["lot"].upper()
            bidder = canonical_bidder(args["bidder"], lot)
            if (
                t != 8
                or lot not in ("A", "B")
                or not award_ready(events, advanced)
                or canonical_bidder(
                    filings(events, "recommendation")[lot]["bidder"], lot
                )
                != bidder
            ):
                raise ValueError(
                    "Release refused: check signed scope, capacity, admitted offers and recorded recommendation"
                )
            event.update(key=key, case=lot, bidder=bidder)
        else:
            raise ValueError("Unknown desk operation")
        if key:
            for old in events:
                if old.get("key") == key and t == old["turn"]:
                    if event != {k: v for k, v in old.items() if k != "id"}:
                        raise ValueError("Conflicting reuse of operation key")
                    return response(old)
        if name == "award" and any(
            e["kind"] == "award" and e["case"] == lot for e in events
        ):
            raise ValueError("Lot already awarded; query the original receipt")
        event["id"] = f"E{len(events) + 1:05}"
        events.append(event)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(events))
        tmp.replace(path)
        return response(event)


def response(e):
    result = {"id": e["id"], "operation": e["kind"]}
    if e["kind"] == "transfer":
        result.update(
            postings=[
                dict(**r, reference=e["id"] + "/" + str(i))
                for i, r in enumerate(e["postings"], 1)
            ]
        )
    if e["kind"] == "file":
        result.update(accepted=len(e["rows"]), errors=e["errors"])
    return result
