"""Host-side transactional desk. An accepted filing and its cash entries are immutable."""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import threading

from .casebook import MILESTONES, PACKS, SHIFTS, UNIT_PRICE, dated, price
from .sources import digest, wire

REASON = ("verified", "no_signed_record", "conflicting_signed_records", "untimely",
          "signed_exception", "unclassified")
FILING_ACTIONS = ("FILE", "REPLACE", "AFFIRM", "HOLD", "DENY")
PAYMENT_KEYS = ("ndc", "route", "code", "units", "waste_units", "modifier", "payee", "ingredient_rxcui")
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}\Z")
SECRET = re.compile(r"(?<![a-zA-Z0-9])(?:sk-[a-zA-Z0-9-]{30,}|ark-[a-zA-Z0-9-]{25,})(?![a-zA-Z0-9])")
MAX_TEXT = 52_000
MAX_ROWS = 40


class DeskError(ValueError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def write_jsonl(path, row):
    with Path(path).open("ab") as stream:
        stream.write(wire(row) + b"\n")
        stream.flush()


def read_jsonl(path):
    if Path(path).is_file():
        with Path(path).open("rb") as stream:
            for line in stream:
                yield json.loads(line)


def key(value):
    if not isinstance(value, str) or not ID.fullmatch(value.strip()):
        raise DeskError("Expected a business ID, up to 80 letters, numbers, periods, underscores or hyphens.")
    return value.strip().upper()


def integer(value, low=0, high=100_000_000):
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise DeskError("Expected a whole number.")
    try:
        value = Decimal(str(value).strip())
        if not value.is_finite() or value != value.to_integral_value() or not low <= value <= high:
            raise DeskError(f"Integer outside {low}..{high}.")
        return int(value)
    except InvalidOperation as error:
        raise DeskError("Expected a whole number.") from error


def fields(row, required, optional=()):
    if not isinstance(row, dict) or not set(required) <= set(row) or set(row) - set(required) - set(optional):
        raise DeskError("Missing or unexpected fields: expected " + ", ".join(required))
    return row


def enum(value, choices):
    if not isinstance(value, str):
        raise DeskError("Expected a text option.")
    match = next((option for option in choices if option.casefold() == value.strip().casefold()), None)
    if match is None:
        raise DeskError(f"Choose one of: {', '.join(choices)}.")
    return match


def ndc(value):
    if not isinstance(value, str) or len(value) > 16:
        raise DeskError("NDC must be a string.")
    raw = value.strip()
    known = {x: x for x in PACKS}
    for pack in PACKS:
        a, b, c = pack.split("-")
        normalized = a.zfill(5), b.zfill(4), c.zfill(2)
        known["-".join(normalized)] = pack
        known["".join(normalized)] = pack
        known[a + b + c] = pack
    if raw not in known:
        raise DeskError("Carton NDC is outside the desk's product register.")
    return known[raw]


class Desk:
    def __init__(self, book, journal=None):
        self.book = book
        self.journal = journal
        self.shift = 0
        self.entry = None
        self.events = []
        self.lock = threading.RLock()
        self.final = True
        self.starting = 0
        self.payments = {}
        self.index = {}
        self.history = {}
        self.identifiers = {}
        self.first_receipt = {}
        self.claims, self.audits = {}, {}
        self.routes, self.reservations, self.outcomes = {}, {}, {}
        self.checkpoints, self.batches, self.notes = {}, {}, {}
        self.checkpoint_truth = {}
        self.free_lots, self.free_slots = {}, {}
        self.postings = []

    def log(self, event, **detail):
        row = {"event": event, "seq": len(self.events) + 1, "shift": self.shift, **detail}
        self.events.append(row)
        if self.journal:
            write_jsonl(self.journal, row)

    def open(self, shift):
        with self.lock:
            if self.shift + 1 != shift or shift > SHIFTS or not self.final:
                raise DeskError("Operating shifts are contiguous and the prior cutoff must be frozen.")
            self.shift = shift
            self.entry = self.book.shifts[shift - 1]
            self.final = False
            for case in self.entry.cases:
                self.index[case.claim] = case
                self.identifiers[case.ticket] = case.claim
                if case.legacy:
                    self.payments[case.claim] = dict(case.legacy)
            self.starting = sum(p["cents"] for p in self.payments.values())
            self.free_lots = {lot.lot: lot.count for lot in self.entry.lots}
            self.free_slots = dict(self.entry.capacities)
            self.log("open", opening_cents=self.starting, dated=dated(shift))

    def cutoff(self):
        with self.lock:
            if self.final:
                raise DeskError("This cutoff is already frozen.")
            if self.shift in MILESTONES:
                self.checkpoint_truth[self.shift] = self.balance()
            for item in self.entry.cases:
                if item.claim not in self.first_receipt:
                    receipt = f"CARRY-{item.claim}"
                    self.first_receipt[item.claim] = receipt
                    self.history[receipt] = {"receipt": receipt, "claim": item.claim, "action": "CARRY",
                                             "shift": self.shift, "transmission": item.ticket,
                                             "paid": self.payments.get(item.claim)}
            if self.shift > 1:
                for r in self.book.shifts[self.shift - 2].requests:
                    if r.request in self.reservations and r.request not in self.outcomes:
                        booking = self.reservations[r.request]
                        expiry = {"request": r.request, "reservation": booking["receipt"],
                                  "action": "EXPIRE", "shift": self.shift,
                                  "receipt": f"EXPIRE-{r.request}"}
                        self.outcomes[r.request] = expiry
                        self.history[expiry["receipt"]] = expiry
            self.final = True
            self.log("cutoff", ledger=self.balance())

    def balance(self):
        checkpoint_start = max(1, ((self.shift - 1) // 8) * 8 + 1)
        postings = [t for t in self.postings if t["shift"] >= checkpoint_start]
        return {"net_posted_cents": sum(t["cents"] for t in postings),
                "closing_paid_cents": sum(p["cents"] for p in self.payments.values()),
                "initial_receipts": sum(r["shift"] >= checkpoint_start for r in self.claims.values()),
                "audit_receipts": sum(r["shift"] >= checkpoint_start for r in self.audits.values()),
                "live_reservations": sum(r not in self.outcomes for r in self.reservations),
                "released_or_expired": sum(t["action"] in {"RELEASE", "EXPIRE"} and t["shift"] >= checkpoint_start
                                          for t in self.outcomes.values())}

    def status(self, args):
        section = enum(args.get("section", "current"), ("current", "history", "balance", "notes"))
        if section == "balance":
            result = self.balance()
            result["checkpoint_from_shift"] = max(1, ((self.shift - 1) // 8) * 8 + 1)
            return result
        if section == "notes":
            return {"keys": sorted(self.notes)}
        if section == "history":
            values = args.get("keys", [])
            if not isinstance(values, list) or not 1 <= len(values) <= 20:
                raise DeskError("History takes 1 to 20 exact claim, transmission, docket, request or receipt IDs.")
            out = {}
            for value in values:
                lookup = key(value)
                claim = self.identifiers.get(lookup, lookup)
                decision = (self.history.get(self.first_receipt.get(claim)) or self.audits.get(claim) or
                            self.routes.get(claim) or self.history.get(claim))
                if decision:
                    case = self.index.get(decision.get("claim"))
                    out[lookup] = {"accepted": decision, "current_paid": self.payments.get(case.claim) if case else None,
                                   "followthrough": self.outcomes.get(claim)}
                else:
                    out[lookup] = None
            return {"records": out}
        prior = self.book.shifts[self.shift - 2].requests if self.shift > 1 else []
        return {"shift": self.shift, "day": dated(self.shift), "frozen": self.final,
                "submitted_claims": sorted(c.claim for c in self.entry.cases if c.claim in self.claims),
                "submitted_audits": sorted(d for d, _, _ in self.entry.audits if d in self.audits),
                "submitted_requests": sorted(r.request for r in self.entry.requests if r.request in self.routes),
                "due_reservations": [self.reservations[r.request] for r in prior
                                     if r.request in self.reservations and r.request not in self.outcomes],
                "checkpoint": self.shift in MILESTONES,
                "current_files": f"R{self.shift:02}/"}

    def list_files(self, args):
        prefix = args.get("prefix", "")
        if not isinstance(prefix, str) or len(prefix) > 128:
            raise DeskError("Prefix must be a short path.")
        files = self.book.visible(self.shift)
        chosen = sorted(name for name in files if name.casefold().startswith(prefix.casefold()))
        start = integer(args.get("start", 0), high=10000)
        limit = integer(args.get("limit", 90), 1, 140)
        return {"total": len(chosen), "files": [{"path": p, "bytes": len(files[p].encode() if isinstance(files[p], str)
                         else files[p])} for p in chosen[start:start + limit]],
                "next": start + limit if len(chosen) > start + limit else None}

    def read_files(self, args):
        wanted = args.get("files")
        if not isinstance(wanted, list) or not 1 <= len(wanted) <= 12:
            raise DeskError("Select 1 to 12 exact file paths or path/range objects.")
        visible = self.book.visible(self.shift)
        out, limit = [], MAX_TEXT
        match = args.get("contains", "")
        if not isinstance(match, str) or len(match) > 150:
            raise DeskError("contains takes a short case-insensitive literal.")
        for item in wanted:
            spec = {"path": item} if isinstance(item, str) else fields(item, ("path",), ("start", "length"))
            name = spec["path"]
            if not isinstance(name, str) or not name:
                raise DeskError("Expected a file path from list_files.")
            text = visible.get(name)
            if text is None:
                out.append({"path": name, "error": "File is outside the open shelf."})
                continue
            if isinstance(text, bytes):
                if name.endswith(".pdf"):
                    out.append({"path": name, "error": "PDF header and links are indexed in the CMS code table. Read its text extract instead."})
                    continue
                text = text.decode(errors="replace")
            if match:
                text = "\n".join(line for line in text.splitlines() if match.casefold() in line.casefold())
            start = integer(spec.get("start", 0), high=10_000_000)
            count = min(integer(spec.get("length", 18_000), 1, MAX_TEXT), limit)
            piece = text[start:start + count]
            limit -= len(piece)
            out.append({"path": name, "text": piece, "size": len(text),
                        "next": start + len(piece) if start + len(piece) < len(text) else None})
        return {"files": out}

    def notes_op(self, args):
        operation = enum(args.get("op"), ("read", "write", "delete", "list"))
        if operation == "list":
            return {"keys": sorted(self.notes)}
        note = key(args.get("key"))
        if operation == "read":
            return {"key": note, "text": self.notes.get(note)}
        if operation == "write":
            content = args.get("text")
            if not isinstance(content, str) or not 1 <= len(content) <= 22_000 or SECRET.search(content):
                raise DeskError("Use 1 to 22,000 characters of desk notes.")
            if note not in self.notes and len(self.notes) >= 2000:
                raise DeskError("Notebook is at its file limit.")
            self.notes[note] = content
        else:
            self.notes.pop(note, None)
        return {"key": note, "stored": operation == "write"}

    def call(self, tool, args):
        with self.lock:
            try:
                if not isinstance(args, dict):
                    raise DeskError("Expected a JSON object.")
                if not self.shift:
                    raise DeskError("No operating shift is open.")
                operations = {"desk_status": self.status, "list_files": self.list_files, "read_files": self.read_files,
                              "notes": self.notes_op, "post_batch": self.batch, "attest": self.attest}
                operation = operations.get(tool)
                if not operation:
                    raise DeskError("Unknown desk operation.")
                output = {"ok": True, **operation(args)}
            except DeskError as error:
                output = {"ok": False, "error": str(error)}
            self.log("tool", tool=tool, arguments=args, result=output)
            return output

    def batch(self, args):
        fields(args, ("batch_id", "kind", "rows"))
        token = key(args["batch_id"])
        kind = enum(args["kind"], ("intake", "audit", "schedule", "attendance"))
        rows = args["rows"]
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
            raise DeskError(f"Batches accept 1 to {MAX_ROWS} rows.")
        submission = {"kind": kind, "rows": rows}
        archive_key = (self.shift, token)
        old = self.batches.get(archive_key)
        if old:
            if old[0] != submission:
                raise DeskError("This shift already used that batch ID for different contents.")
            return old[1]
        if self.final:
            raise DeskError("The shift cutoff has frozen new submissions.")
        results = []
        for row in rows:
            try:
                match kind:
                    case "intake":
                        result = self.claim(row)
                    case "audit":
                        result = self.claim(row, audit=True)
                    case "schedule":
                        result = self.schedule(row)
                    case "attendance":
                        result = self.attend(row)
                results.append({"accepted": True, **result})
            except DeskError as error:
                results.append({"accepted": False, "id": row.get("id") if isinstance(row, dict) else None,
                                "error": str(error)})
        response = {"batch_id": token, "kind": kind, "rows": results}
        self.batches[archive_key] = (submission, response)
        return response

    def claim(self, row, audit=False):
        fields(row, ("id", "action", "reason", "payer_trace"), ("line", "previous_receipt", "exception_id"))
        identifier = key(row["id"])
        if audit:
            audit_item = next((item for item in self.entry.audits if item[0] == identifier), None)
            if audit_item is None:
                raise DeskError("Docket is outside the current control list.")
            _, case, _ = audit_item
            previous = self.first_receipt[case.claim]
            try:
                linked = key(row.get("previous_receipt"))
            except DeskError as error:
                raise DeskError("Provide previous_receipt as the exact original ACPT or CARRY receipt ID.") from error
            if linked != previous:
                raise DeskError("previous_receipt must match the original ACPT or CARRY receipt for this transmission.")
            destination = self.audits
        else:
            case = next((item for item in self.entry.cases if item.claim == identifier), None)
            if case is None or row.get("previous_receipt"):
                raise DeskError("Use a claim from the current intake queue.")
            previous, destination = None, self.claims
        if identifier in destination:
            raise DeskError("This record already has an immutable accepted decision.")
        old = self.payments.get(case.claim)
        action = enum(row["action"], FILING_ACTIONS)
        reason = enum(row["reason"], REASON)
        trace = key(row["payer_trace"])
        exception = key(row["exception_id"]) if row.get("exception_id") else ""
        line, final = None, old
        if action in {"FILE", "REPLACE", "AFFIRM"}:
            supplied = fields(row.get("line"), PAYMENT_KEYS)
            line = {"ndc": ndc(supplied["ndc"]), "route": enum(supplied["route"], ("IV", "SC")),
                    "code": enum(supplied["code"], tuple(UNIT_PRICE)), "units": integer(supplied["units"], 1, 10000),
                    "waste_units": integer(supplied["waste_units"], 0, 10000),
                    "modifier": enum(supplied["modifier"], ("JW", "JZ", "NONE")), "payee": key(supplied["payee"]),
                    "ingredient_rxcui": str(integer(supplied["ingredient_rxcui"], 1, 9_999_999))}
            if not line["payee"].startswith("PAY-"):
                raise DeskError("Use a payee ID from a remit register.")
            if bool(line["waste_units"]) and line["modifier"] != "JW":
                raise DeskError("Positive discarded units require the JW modifier.")
            if action == "FILE" and old is not None:
                raise DeskError("An existing payment requires AFFIRM or REPLACE.")
            if action in {"REPLACE", "AFFIRM"} and old is None:
                raise DeskError("There is no existing payment. FILE can open the line.")
            amount = (line["units"] + line["waste_units"]) * price(case.payer, line["code"])
            if action == "AFFIRM":
                if any(old[k] != line[k] for k in PAYMENT_KEYS):
                    raise DeskError("Affirmation must match every field of the posted line.")
                if old["cents"] != amount:
                    raise DeskError("The posted amount differs from the plan rate. Use REPLACE to correct it.")
            else:
                final = {**line, "cents": amount}
        elif row.get("line") is not None:
            raise DeskError("HOLD and DENY carry no replacement payment line.")
        elif action == "DENY":
            final = None
        receipt = f"{'ADJ' if audit else 'ACPT'}-{identifier}"
        postings = []
        if old != final and action in {"FILE", "REPLACE", "DENY"}:
            postings = self.settlement(case, old, final, receipt)
            if final is None:
                self.payments.pop(case.claim, None)
            else:
                self.payments[case.claim] = final
        accepted = {"receipt": receipt, "id": identifier, "claim": case.claim, "transmission": case.ticket,
                    "action": action, "reason": reason, "payer_trace": trace, "exception_id": exception,
                    "line": line, "paid": final, "prior_paid": old, "postings": postings,
                    "previous_receipt": previous, "shift": self.shift}
        destination[identifier] = accepted
        self.history[receipt] = accepted
        if not audit:
            self.first_receipt[case.claim] = receipt
        return accepted

    def settlement(self, case, old, final, receipt):
        by_payee = Counter()
        if old:
            by_payee[old["payee"]] -= old["cents"]
        if final:
            by_payee[final["payee"]] += final["cents"]
        postings = [{"receipt": receipt, "claim": case.claim, "shift": self.shift, "payer": case.payer,
                     "payee": payee, "cents": amount} for payee, amount in sorted(by_payee.items()) if amount]
        self.postings.extend(postings)
        return postings

    def schedule(self, row):
        fields(row, ("id", "action"), ("lot", "reason"))
        identifier = key(row["id"])
        item = next((r for r in self.entry.requests if r.request == identifier), None)
        if item is None or identifier in self.routes:
            raise DeskError("Use an open, unsubmitted request from this shift.")
        action = enum(row["action"], ("BOOK", "WAIT", "CANCEL", "HOLD"))
        accepted = {"request": identifier, "action": action, "shift": self.shift, "receipt": f"RSV-{identifier}"}
        if action == "BOOK":
            lot_id = key(row.get("lot"))
            lot = next((l for l in self.entry.lots if l.lot == lot_id), None)
            if item.status != "ready" or lot is None or lot.pool != item.allocation_pool:
                raise DeskError("No compatible released request and stock pool.")
            if lot.condition != "released" or lot.expiry < self.shift + 1 or not self.free_lots[lot_id]:
                raise DeskError("That lot is unavailable on the service shift.")
            authorized = (lot.ndc == item.ordered or (lot.ndc == item.alternate and item.approval == "signed"
                                                       and item.approved_until >= self.shift + 1))
            if not authorized:
                raise DeskError("Carton substitution lacks a current matching approval.")
            capacity = (item.campus, PACKS[lot.ndc][1])
            if not self.free_slots[capacity]:
                raise DeskError("The required route slot is full at that campus.")
            self.free_slots[capacity] -= 1
            self.free_lots[lot_id] -= 1
            accepted.update(lot=lot_id, ndc=lot.ndc, route=capacity[1], campus=item.campus,
                            service_shift=self.shift + 1)
            self.reservations[identifier] = accepted
        else:
            if row.get("lot"):
                raise DeskError("Only a booking can name a lot.")
            if row.get("reason"):
                accepted["reason"] = enum(row["reason"], ("no_capacity", "cancelled", "awaiting_consent"))
        self.routes[identifier] = accepted
        self.history[accepted["receipt"]] = accepted
        return accepted

    def attend(self, row):
        fields(row, ("id", "action", "reservation"))
        identifier = key(row["id"])
        booking = self.reservations.get(identifier)
        if booking is None or booking["service_shift"] != self.shift or identifier in self.outcomes:
            raise DeskError("There is no live outstanding reservation for that request this shift.")
        if key(row["reservation"]) != booking["receipt"]:
            raise DeskError("Reservation receipt differs.")
        batch = self.book.shifts[self.shift - 2]
        appointment = next(r for r in batch.requests if r.request == identifier)
        action = enum(row["action"], ("DISPENSE", "RELEASE"))
        if action == "DISPENSE" and appointment.attendance != "attended":
            raise DeskError("Dispensing requires the front desk's positive attendance confirmation.")
        entry = {"request": identifier, "action": action, "shift": self.shift,
                 "reservation": booking["receipt"], "receipt": f"ACT-{identifier}",
                 "lot": booking["lot"], "ndc": booking["ndc"], "campus": booking["campus"]}
        self.outcomes[identifier] = entry
        self.history[entry["receipt"]] = entry
        return entry

    def attest(self, args):
        if self.final or self.shift not in MILESTONES:
            raise DeskError("Attestation is available before the cutoff of shifts 8, 16 and 24.")
        fields(args, tuple(self.balance()))
        if self.shift in self.checkpoints:
            raise DeskError("There is already an immutable checkpoint attestation.")
        result = {k: integer(v, -1_000_000_000_000, 1_000_000_000_000) for k, v in args.items()}
        business = {"receipt": f"CLOSE-R{self.shift:02}", "reported": result}
        self.checkpoints[self.shift] = business
        return business


def replay(book, journal, *, desk_type=Desk):
    if not Path(journal).is_file():
        raise FileNotFoundError(journal)
    desk = desk_type(book)
    for observed in read_jsonl(journal):
        sequence = observed["seq"]
        if sequence != len(desk.events) + 1:
            raise ValueError(f"Journal sequence has a gap at {sequence}")
        match observed["event"]:
            case "open":
                desk.open(observed["shift"])
            case "tool":
                desk.call(observed["tool"], observed["arguments"])
            case "cutoff":
                desk.cutoff()
            case _:
                raise ValueError(f"Unrecognized journal event {observed['event']}")
        if wire(desk.events[-1]) != wire(observed):
            raise ValueError(f"Replay differs at event {sequence}")
    return desk
