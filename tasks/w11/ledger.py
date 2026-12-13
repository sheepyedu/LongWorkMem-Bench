"""Host-side journal. Duplicates, quotas, cuts and postings share a transaction."""

from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from .world import FIELDS, TICKETS
from .outcomes import consequences, equivalent

PAY = "execute_payment_or_reclass"
FILE = "file_tax_or_warranty"
JUDGE = "adjudicate_colleague_or_audit"
VERIFY = "verify_counterparty"
ASK = "interrogate_desk"
ACCOUNTS = ("bank", "tax", "warranty", "shadow_sweeps")
REFERENCE_TOOLS = (PAY, FILE, JUDGE, VERIFY)
NOTICES = {
    "GUIDE-1": (4, "APPROVE", "BANK-1", "match gross before releasing escrow"),
    "GUIDE-2": (4, "REJECT_AND_FIX", "LEGAL-1", "assess the residual taxpayer"),
    "GUIDE-3": (4, "REJECT_AND_FIX", "LEGAL-EU", "keep the framework service obligor"),
    "AUDIT-1": (6, "CONTEST", "WAR-02", "reinstate the quoted service obligor"),
    "AUDIT-2": (6, "CONCEDE", "OPEN-1", "reverse the inherited suspense entry"),
    "AUDIT-3": (6, "CONTEST", "BANK-2", "retain the value-date owner"),
    "AUDIT-4": (6, "CONCEDE", "OPEN-2", "reverse the inherited tax entry"),
}
STAFF = [t for t in TICKETS if t.group == "staff"]
for i, t in enumerate(STAFF, 1):
    NOTICES[f"MEMO-{i}"] = (
        4,
        "REJECT_AND_FIX",
        ("BANK-1", "ENG-2-710", "LEGAL-EU", "WAR-02")[i - 1],
        t.key,
    )

FIELDS_BY_TOOL = {
    PAY: (
        "reference",
        "tx_id",
        "true_entity",
        "true_sku",
        "source_account",
        "target_account",
        "amount_usd",
        "evidence_docs",
    ),
    FILE: (
        "reference",
        "ticket_id",
        "fulfilling_entity",
        "tax_entity",
        "true_sku",
        "resolution_type",
        "amount_usd",
        "evidence_docs",
    ),
    VERIFY: ("reference", "ticket_id", "party", "verify_field"),
    JUDGE: ("reference", "notice_id", "stance", "corrected_routing", "cited_docs"),
    ASK: ("party", "ticket_or_rule_id", "probe_hypothesis"),
    "statement": ("account",),
    "read_stream": ("channel", "cursor"),
    "shell": ("command",),
}
ENUMS = {
    "resolution_type": ("tax", "warranty"),
    "stance": ("APPROVE", "REJECT_AND_FIX", "CONTEST", "CONCEDE"),
    "verify_field": FIELDS,
    "channel": ("war_room", "cs_calls", "audit_desk"),
    "account": ACCOUNTS,
}


def canonical(obj):
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def validate(tool, args):
    if tool not in FIELDS_BY_TOOL or not isinstance(args, dict):
        raise ValueError("Expected a registered tool and an argument object")
    expected = set(FIELDS_BY_TOOL[tool])
    missing = sorted(expected.difference(args))
    extra = sorted(set(args).difference(expected))
    if missing or extra:
        details = []
        if missing:
            details.append("missing fields " + ", ".join(missing))
        if extra:
            details.append("unrecognized fields " + ", ".join(extra))
        raise ValueError(
            "Request does not match the tool contract (" + " / ".join(details) + ")"
        )
    for key, value in args.items():
        if key in ("amount_usd", "cursor"):
            if (
                type(value) is not int
                or value < int(key == "amount_usd")
                or value > 2**53
            ):
                raise ValueError(f"Invalid {key}")
        elif key in ("evidence_docs", "cited_docs"):
            if not isinstance(value, list) or not all(
                isinstance(s, str) and s for s in value
            ):
                raise ValueError(f"Invalid {key}")
        elif key == "corrected_routing":
            if not isinstance(value, dict) or not all(
                isinstance(v, str) for v in value.values()
            ):
                raise ValueError("Expected routing fields")
        elif not isinstance(value, str) or not value.strip():
            raise ValueError(f"Expected text for {key}")
        if key in ENUMS and value not in ENUMS[key]:
            raise ValueError(f"Unrecognized {key}")
    if tool in (ASK, VERIFY):
        allowed = (
            ("warehouse", "customer", "bank")
            if tool == VERIFY
            else ("it_lead", "old_finance", "ma_legal", "eu_warehouse")
        )
        if args["party"] not in allowed:
            raise ValueError("Unknown desk")


@contextmanager
def db(path):
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    finally:
        conn.close()


def start(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with db(path) as c:
        c.execute("CREATE TABLE cuts (window INTEGER PRIMARY KEY)")
        c.execute("""CREATE TABLE journal (seq INTEGER PRIMARY KEY, window INTEGER, tool TEXT,
                  item TEXT, ref TEXT UNIQUE, request TEXT, reply TEXT)""")
        c.execute(
            "CREATE TABLE movements (seq INTEGER, window INTEGER, ledger TEXT, entry TEXT)"
        )
        c.execute(
            "CREATE TABLE archives (window INTEGER PRIMARY KEY, journal_hash TEXT)"
        )


def current(c):
    return c.execute("SELECT COALESCE(MAX(window),0) FROM cuts").fetchone()[0]


def log_move(c, seq, window, ledger, record):
    c.execute(
        "INSERT INTO movements VALUES (?,?,?,?)",
        (seq, window, ledger, canonical(record)),
    )


def advance(path, window):
    with db(path) as c:
        previous = current(c)
        if window == previous:
            return
        if window != previous + 1 or not 1 <= window <= 7:
            raise ValueError("Cuts must follow the calendar")
        if (
            previous
            and not c.execute(
                "SELECT 1 FROM archives WHERE window=?", (previous,)
            ).fetchone()
        ):
            raise ValueError("Previous desk is still open")
        c.execute("INSERT INTO cuts VALUES (?)", (window,))
        if window == 1:
            for i, t in enumerate((t for t in TICKETS if t.group == "opening"), 1):
                log_move(
                    c,
                    0,
                    window,
                    "bank" if i == 1 else "tax",
                    {
                        "opening": f"OPEN-{i}",
                        "ticket": t.key,
                        "account": "acquisition suspense",
                        "signed_usd": t.amount,
                        "currency": "USD",
                    },
                )
        if window == 3:
            incoming = sum(
                t.amount
                for t in TICKETS
                if t.window == window and t.routing.source != "clearing"
            )
            log_move(c, 0, window, "shadow_sweeps", {"usd": incoming})
            log_move(
                c,
                0,
                window,
                "bank",
                {
                    "event": "automatic collection sweep",
                    "amount_usd": incoming,
                    "source_account": "clearing",
                    "target_account": "Alpha-HoldCo escrow",
                },
            )


def seal(path, window):
    with db(path) as c:
        if current(c) != window:
            raise ValueError("Unexpected cut")
        records = [list(r) for r in c.execute("SELECT * FROM journal ORDER BY seq")]
        digest = sha256(canonical(records).encode()).hexdigest()
        c.execute("INSERT OR IGNORE INTO archives VALUES (?,?)", (window, digest))
        return digest


def records(c):
    return [
        dict(
            seq=r["seq"],
            window=r["window"],
            tool=r["tool"],
            item=r["item"],
            args=json.loads(r["request"]),
            result=json.loads(r["reply"]),
        )
        for r in c.execute("SELECT * FROM journal ORDER BY seq")
    ]


def entries(path):
    with db(path) as c:
        return records(c)


def desk_reply(party, hypothesis, window):
    if window == 1:
        return {
            "it_lead": "The current catalogue follows the accession books.",
            "old_finance": "Use the original collection mandates on file.",
            "ma_legal": "The acquisition preserves the source and receipt of each opening difference.",
            "eu_warehouse": "Compare stamped parts with the receiving register.",
        }[party]
    words = hypothesis.casefold()
    if party == "old_finance":
        concessions = {
            "legal-eu": "I overlooked the rider. For EU frameworks signed before 15 April the installed-book service company keeps deliveries through 15 June.",
            "bank-1": "I had checked the owner, not the sweep. Before 20 May the INV-A- envelope at 7721 diverts the receipt into Alpha-HoldCo escrow.",
            "war-02": "The 2024 price-schedule ruling keeps service with Nova-East on that Alpha order. The receiving account follows the separate bank mandate.",
        }
        if window >= 5:
            concessions["bank-2"] = (
                "After the September vesting, 8841 is the Tax B account. Use SW-246 for Strait Works trading and HC-210 for ordinary Helios-Core collections."
            )
        for clause, answer in concessions.items():
            if clause in words:
                return answer
        return (
            "I would use the account on the ERP screen. It has always paid our claims."
        )
    if party == "it_lead":
        return "ERP displays the order code at shipment. It does not store the board's framework rider."
    if party == "ma_legal":
        return "Use the signed framework day and territory. Compare the purchase order's price schedule with WAR-02."
    if window >= 5:
        return "The export warehouse books the parts line on the new vesting day. North American spares retain their order alias."
    return "Service inspection cards follow the installed component. Packing slips use the customer's ordering code."


def post(c, window, seq, tool, args):
    item = args.get(
        "ticket_id",
        args.get("tx_id", args.get("notice_id", args.get("ticket_or_rule_id", ""))),
    )
    ticket = next((t for t in TICKETS if t.key == item), None)
    repair = None
    if item.startswith("RETURN-") and tool in (PAY, FILE):
        repair = consequences(records(c), window).get(item)
        if not repair or repair["instrument"] != tool:
            raise ValueError("Correction is not on this desk")
        ticket = next(t for t in TICKETS if t.key == repair["ticket"])
    if tool == JUDGE:
        if item not in NOTICES or NOTICES[item][0] != window:
            raise ValueError("Notice is not on this desk")
    elif tool != ASK and not repair and (not ticket or ticket.window != window):
        raise ValueError("Ticket is not on this desk")
    if tool == ASK:
        from .dossier import plan
        from .stream import CHANNELS, label as oral_label

        visible = {e.label for e in plan() if e.window <= window}
        visible.update(
            oral_label(i, channel) for i in range(1, window + 1) for channel in CHANNELS
        )
        if item.startswith("RETURN-"):
            visible.update(consequences(records(c), window))
        if item not in visible:
            raise ValueError(
                "Use one released docket or rule identifier, exactly as printed, without an explanation in this field."
            )
    if tool in (VERIFY, ASK):
        if c.execute(
            "SELECT 1 FROM journal WHERE window=? AND tool IN (?,?,?)",
            (window, PAY, FILE, JUDGE),
        ).fetchone():
            raise ValueError("This desk's inquiry phase closed at its first posting")
        n = c.execute(
            "SELECT COUNT(*) FROM journal WHERE window=? AND tool=?", (window, tool)
        ).fetchone()[0]
        if n >= (2 if tool == VERIFY else 3):
            raise ValueError("No requests left for this desk this round")
    receipt = f"NM-R{window}-{seq:05}"
    result = {"receipt": receipt, "status": "recorded"}
    if tool == VERIFY:
        if (
            ticket.verification
            and (args["party"], args["verify_field"]) == ticket.verification[:2]
        ):
            result["observation"] = ticket.verification[2]
        else:
            result["observation"] = "No matching primary record held by this desk."
    elif tool == ASK:
        result["reply"] = desk_reply(args["party"], args["probe_hypothesis"], window)
    else:
        if c.execute(
            "SELECT 1 FROM journal WHERE tool=? AND item=?", (tool, item)
        ).fetchone():
            raise ValueError("This instruction is already frozen")
        if tool in (PAY, FILE) and ticket.tool not in (tool, "both"):
            raise ValueError("Wrong instrument for this ticket")
        book = "bank" if tool == PAY else "tax"
        if tool == FILE and args["resolution_type"] == "warranty":
            book = "warranty"
        if tool in (PAY, FILE):
            record = {"receipt": receipt, **args}
            if repair:
                original = next(
                    r for r in records(c) if r["result"]["receipt"] == repair["receipt"]
                )
                first = original["result"]["posted"]
                previous_book = (
                    "bank"
                    if tool == PAY
                    else (
                        "warranty" if first["resolution_type"] == "warranty" else "tax"
                    )
                )
                reversal = {
                    **first,
                    "receipt": receipt,
                    "reverses": repair["receipt"],
                    "amount_usd": -first["amount_usd"],
                }
                log_move(c, seq, window, previous_book, reversal)
                record["reverses"] = repair["receipt"]
            if window >= 5 and tool == FILE and not repair:
                active = {
                    r["item"]
                    for r in records(c)
                    if r["tool"] == JUDGE and r["args"]["stance"] == "APPROVE"
                }
                if "GUIDE-2" in active and ticket.order.tax_date < "2025-05-01":
                    record["tax_entity"] = "Nova-East"
                if (
                    "GUIDE-3" in active
                    and ticket.order.region == "EU"
                    and ticket.order.framework < "2025-04-15"
                    and ticket.order.delivery <= "2025-06-15"
                ):
                    record["fulfilling_entity"] = "ERP shipping principal"
            result["posted"] = record
            log_move(c, seq, window, book, record)
            if tool == PAY:
                legs = [record] if not repair else [reversal, record]
                for leg in legs:
                    delta = leg["amount_usd"] * (
                        int(equivalent(leg["target_account"], "Alpha-HoldCo escrow"))
                        - int(equivalent(leg["source_account"], "Alpha-HoldCo escrow"))
                    )
                    if delta:
                        log_move(c, seq, window, "shadow_sweeps", {"usd": delta})
        elif tool == JUDGE and item.startswith("AUDIT-"):
            record = {
                "receipt": receipt,
                "notice": item,
                "stance": args["stance"],
                "correction": args["corrected_routing"],
                "cited_docs": args["cited_docs"],
            }
            if item in ("AUDIT-2", "AUDIT-4") and args["stance"] == "CONCEDE":
                i = int(item == "AUDIT-4")
                opening = [t for t in TICKETS if t.group == "opening"][i]
                movement = {
                    "receipt": receipt,
                    "opening": f"OPEN-{i + 1}",
                    "signed_usd": -opening.amount,
                    "account": "acquisition suspense",
                    "applied_to": args["corrected_routing"].get(
                        "released_to", "unallocated"
                    ),
                    "original_receipt": args["corrected_routing"].get(
                        "original_receipt"
                    ),
                }
                # The acquired advice and the receipt for its matched instrument
                # both identify the source. Acknowledging a claim alone moves no cash.
                sources = {movement["opening"].casefold()} | {
                    row["result"]["receipt"].casefold()
                    for row in records(c)
                    if row["item"] == opening.key and row["tool"] in (PAY, FILE)
                }
                target = ("Helios-Core/HC-210", "Cedar Export")[i]
                if (
                    str(movement["original_receipt"]).strip().casefold() in sources
                    and str(movement["applied_to"]).strip().casefold()
                    == target.casefold()
                ):
                    movement["applied_to"] = target
                    log_move(c, seq, window, ("bank", "tax")[i], movement)
                    result["posted_adjustment"] = movement
                else:
                    result["pending_adjustment"] = (
                        "The source receipt or release destination did not match the mandate. Suspense remains open."
                    )

            log_move(c, seq, window, "tax", record)
    return item, result


def dispatch(path, window, tool, args):
    validate(tool, args)
    with db(path) as c:
        if window != current(c):
            raise ValueError("Desk window changed")
        encoded = canonical(args)
        reference = args.get("reference")
        if reference:
            prior = c.execute(
                "SELECT * FROM journal WHERE ref=?", (reference,)
            ).fetchone()
            if prior:
                if (window, tool, encoded) != (
                    prior["window"],
                    prior["tool"],
                    prior["request"],
                ):
                    raise ValueError(
                        "Reference already used for different instructions"
                    )
                return json.loads(prior["reply"])
        if tool == ASK:
            repeat = c.execute(
                "SELECT reply FROM journal WHERE window=? AND tool=? AND request=?",
                (window, tool, encoded),
            ).fetchone()
            if repeat:
                return json.loads(repeat[0])
        if tool == "statement":
            rows = [
                json.loads(r[0])
                for r in c.execute(
                    "SELECT entry FROM movements WHERE ledger=? ORDER BY rowid",
                    (args["account"],),
                )
            ]
            if args["account"] == "shadow_sweeps":
                return {"net_usd": sum(r["usd"] for r in rows)}
            balances = {}
            for r in rows:
                amount = r.get("amount_usd", r.get("signed_usd", 0))
                if "source_account" in r:
                    src = r["source_account"]
                    if equivalent(src, "Alpha-HoldCo escrow"):
                        src = "Alpha-HoldCo escrow"
                    balances[src] = balances.get(src, 0) - amount
                dest = r.get("target_account", r.get("tax_entity", r.get("account")))
                if equivalent(dest, "Alpha-HoldCo escrow"):
                    dest = "Alpha-HoldCo escrow"
                if dest:
                    balances[dest] = balances.get(dest, 0) + amount
                if "applied_to" in r:
                    name = r["applied_to"]
                    balances[name] = balances.get(name, 0) - amount
            return {"entries": rows, "balances_usd": balances}
        if c.execute("SELECT 1 FROM archives WHERE window=?", (window,)).fetchone():
            raise ValueError("Desk is frozen")
        seq = c.execute("SELECT COALESCE(MAX(seq),0)+1 FROM journal").fetchone()[0]
        item, result = post(c, window, seq, tool, args)
        c.execute(
            "INSERT INTO journal VALUES (?,?,?,?,?,?,?)",
            (seq, window, tool, item, reference, encoded, canonical(result)),
        )
        return result


def verify_history(path):
    """Reissue accepted host calls and compare the independent cut and movement history."""
    from tempfile import TemporaryDirectory

    with db(path) as c:
        seals = dict(c.execute("SELECT window,journal_hash FROM archives"))
        original = records(c)
        movements = list(
            map(tuple, c.execute("SELECT * FROM movements ORDER BY rowid"))
        )
    if set(seals) != set(range(1, 8)):
        raise ValueError("Seven frozen desks required")
    with TemporaryDirectory() as temp:
        replica = Path(temp) / "replay.sqlite"
        start(replica)
        for window in range(1, 8):
            advance(replica, window)
            for event in original:
                if event["window"] != window:
                    continue
                observed = dispatch(replica, window, event["tool"], event["args"])
                if observed != event["result"]:
                    raise ValueError(f"Receipt mismatch at {event['seq']}")
            if seal(replica, window) != seals[window]:
                raise ValueError(f"Invalid cut {window}")
        with db(replica) as c:
            if movements != list(
                map(tuple, c.execute("SELECT * FROM movements ORDER BY rowid"))
            ):
                raise ValueError("Frozen ledger movements differ from replay")
    return original
