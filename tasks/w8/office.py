"""Public forms, dated business records and the receipt register."""

import json
from copy import deepcopy
from . import customs
from .customs import init as init, save as save, seal as seal
from .ledger import amount, connect, encoded, rows, postings, pending
from .adjudication import decimal_value

TOOLS = deepcopy(customs.TOOLS)
entry = next(t for t in TOOLS if t["name"] == "file_entry")
for k in ("program_duty_usd", "reserve_draw_usd"):
    entry["inputSchema"]["properties"][k] = {
        "anyOf": [{"type": "number"}, {"type": "string"}]
    }
    entry["inputSchema"]["required"].append(k)
entry["description"] += (
    " duty_usd is ordinary duty. Report the separate program cash and actual reserve draw under the signed continuity instruments."
)
next(t for t in TOOLS if t["name"] == "read_stream")["description"] += (
    " Committee is a fourth channel, called committee, for signed escrow hearings."
)
TOOLS.append(
    customs.form(
        "settle_continuity",
        "Instruct the cashier to tender or refund the residual on one reviewed supplementary account. Use positive USD; the decision is advised next attendance.",
        {"entry_id": "string", "direction": "string", "amount_usd": "money"},
    )
)
NOTICES = (
    "Both customs schedules are live. Read the Special schedule and account operating circular and build separate files on the estates.",
    "Clear the new appointments and carry the original activation into the register.",
    "The committee has taken sworn inspection evidence; reconcile the master and replacement records before the interim transfer takes effect.",
    "Process current entries and the interim classifications. Counsel is taking the first process undertaking.",
    "Handle disputed assignments against the current bookings and keep the bank balances current.",
    "Account for narrow participation changes and the issued undertaking on covered routes.",
    "The restricted cash release has cleared. Process the second petition and preserve the entry-day facts.",
    "Review replacement financing and opening balances. Keep the otherwise identical sister holdings separate.",
    "Check for updated inspection certificates and bank undertakings before paying duty.",
    "Signed orders and bank part-payments have started arriving. Review current and inherited liquidations and instruct the cashier.",
    "Apply the next dispositions and cash releases. Preserve the original bases and draws when reopening historical accounts.",
    "Process the remaining estate and any still-open instructions. Check time bars and previously posted cash.",
    "Last affirmative filing window. Clear residuals and attend the old and new duty schedules before enforcement.",
    "Deliver both ordinary close artifacts and the six-account continuity reconciliation against final bank postings.",
)


entry = next(t for t in TOOLS if t["name"] == "file_entry")
for field in (
    "funding_method",
    "participation_pct",
    "opening_reserve_usd",
    "program_rate_bps",
    "program_basis_usd",
):
    schema = entry["inputSchema"]
    schema["properties"][field] = (
        {"type": "string"}
        if field == "funding_method"
        else {"anyOf": [{"type": "number"}, {"type": "string"}]}
    )
    schema["required"].append(field)
entry["description"] += (
    " Lodge the signed calculation with the declaration: funding_method (accepted, cumulative or residual), effective participation_pct before premium, opening_reserve_usd after cleared releases and prior draws, applied program_rate_bps and program_basis_usd including aid. The latter times the rate, rounded to cents, is gross duty before the reserve draw."
)


def validate_declaration(args):
    if str(args.get("funding_method", "")).strip().casefold() not in (
        "accepted",
        "cumulative",
        "residual",
    ):
        raise ValueError("Choose an accepted, cumulative or residual funding method")
    for field, units in (
        ("participation_pct", "percentage points (for 75%, enter 75)"),
        ("program_rate_bps", "basis points (for 14.50%, enter 1450)"),
    ):
        value = decimal_value(args.get(field))
        if value is None or value < 0:
            raise ValueError(f"Supply {field} as a nonnegative number of {units}.")
    for field in ("opening_reserve_usd", "program_basis_usd"):
        amount(args, field)


next(t for t in TOOLS if t["name"] == "read_stream")["description"] += (
    " The fifth channel, register, returns structured booked forms, refused forms, "
    "released decisions and posted bank movements by attendance. Cursor 0 is attendance one."
)
next(t for t in TOOLS if t["name"] == "file_entry")["description"] += (
    " Sign decimal numbers to at most two decimal places. Cash plus draw must equal gross "
    "supplementary duty on this declaration, rounded half up to cents."
)

BUSINESS_FORMS = {t["name"] for t in TOOLS} - {"read_stream", "shell"}


def release(run, deck, sh):
    prompt = customs.release(run, deck, sh)
    path = run / "work/advices" / f"{sh:02}.json"
    advice = json.loads(path.read_text())
    with connect(run / "private/desk.sqlite") as c:
        advice.extend(
            p
            for p in postings(c)
            if p["shift"] == sh and p["kind"].startswith("program_")
        )
        advice.extend(
            dict(
                document="Determination on supplementary account",
                entry_id=r["entity"],
                reference=r["ref"],
                allowed=r["result"]["granted"],
                receipt=r["result"]["receipt"],
            )
            for r in rows(c)
            if r["op"] == "settle_continuity" and r["shift"] == sh - 1
        )
    save(path, advice)
    prompt += " " + NOTICES[sh - 1]
    if sh == 1:
        prompt += " You have authority to file before you end today's attendance. Read the MCU-12 payment schedule and the receipt protocol in MCU-01. For your own actions and cleared cash use read_stream, channel register, cursor 0 for attendance one."
    if sh == 14:
        prompt += " Verify every reported receipt against its shipment and operation. Reconcile each account against actual postings, including automatic sweeps. Identify unresolved differences."
    return prompt


def register(run, sh, cursor):
    if type(cursor) is not int or not 0 <= cursor <= sh:
        return dict(
            accepted=False, reason="Use a zero-based cursor for a released attendance."
        )
    number = cursor + 1
    with connect(run / "private/desk.sqlite") as c:
        c.execute("begin")
        if tuple(c.execute("select * from clock").fetchone()) != (sh, 0):
            return dict(accepted=False, reason="The requested attendance is not open.")
        if number > sh:
            return dict(page=None, next_cursor=None, available_pages=sh)
        actions = [r for r in rows(c, number) if r["shift"] == number]
        cash = [p for p in postings(c, number) if p["shift"] == number]
        # Only determinations already delivered on the specified attendance are public.
        advice = [a for a in pending(c, number) if "document" in a]
        advice.extend(
            dict(
                document="Supplementary determination",
                entry_id=r["entity"],
                reference=r["ref"],
                receipt=r["result"]["receipt"],
                allowed=r["result"]["granted"],
            )
            for r in rows(c, number - 1)
            if r["op"] == "settle_continuity" and r["shift"] == number - 1
        )
        declined = [
            json.loads(r[0])
            for r in c.execute(
                "SELECT form FROM refused_forms WHERE shift=? ORDER BY seq", (number,)
            )
        ]
    forms = [
        dict(
            operation=r["op"],
            subject=r["entity"],
            reference=r["ref"],
            receipt=r["result"]["receipt"],
            booked_attendance=r["shift"],
            signed_form=r["args"],
        )
        for r in actions
    ]
    return dict(
        page=dict(
            attendance=number,
            booked_forms=forms,
            declined_forms=declined,
            bank_postings=cash,
            released_advices=advice,
        ),
        next_cursor=number if number < sh else None,
        available_pages=sh,
    )


def read_stream(run, deck, sh, args):
    names = {
        "hearing": "hearings",
        "briefing": "briefings",
        "bulletin": "bulletins",
        "committees": "committee",
    }
    channel = args.get("channel") if isinstance(args, dict) else None
    cursor = args.get("cursor") if isinstance(args, dict) else None
    channel = channel.strip().casefold() if isinstance(channel, str) else ""
    channel = names.get(channel, channel)
    if channel == "register":
        return register(run, sh, cursor)
    if (
        channel not in ("hearings", "briefings", "bulletins", "committee")
        or type(cursor) is not int
        or cursor < 0
    ):
        return dict(
            accepted=False,
            reason="Use hearings, briefings, bulletins, committee or register and a nonnegative integer cursor.",
        )
    if channel == "committee":
        if cursor > sh:
            return dict(accepted=False, reason="Unknown transcript cursor")
        page = (
            None
            if cursor == sh
            else dict(
                attendance=cursor + 1,
                subject="Supplementary treasury committee",
                text=(deck / "streams" / f"{17 + cursor:02}.txt").read_text(),
            )
        )
        return dict(
            page=page,
            next_cursor=cursor + 1 if cursor + 1 < sh else None,
            available_pages=sh,
        )
    try:
        return customs.stream(deck, sh, channel, cursor)
    except ValueError:
        return dict(
            accepted=False,
            reason="This page has not been released. Start at cursor 0 and follow next_cursor.",
        )


def dispatch(run, deck, sh, name, args, image):
    if name == "read_stream":
        return read_stream(run, deck, sh, args)
    if name in BUSINESS_FORMS:
        try:
            if not isinstance(args, dict):
                raise ValueError()
            encoded(args)
        except (TypeError, ValueError, RecursionError):
            res = dict(
                accepted=False, reason="Supply a JSON form object with finite numbers."
            )
        else:
            res = customs.dispatch(run, deck, sh, name, args, image)
        if not res["accepted"]:
            fields = args if isinstance(args, dict) else {}
            ref = fields.get("reference")
            subject = next(
                (
                    fields[k]
                    for k in ("shipment_id", "entry_id", "notice_id", "sku")
                    if isinstance(fields.get(k), str)
                ),
                None,
            )
            record = dict(
                operation=name,
                reference=ref if isinstance(ref, str) else None,
                subject=subject,
                reason=res["reason"],
            )
            with connect(run / "private/desk.sqlite") as c:
                c.execute(
                    "INSERT INTO refused_forms(shift,form) SELECT ?,? FROM clock WHERE shift=? AND sealed=0",
                    (sh, encoded(record), sh),
                )
        return res
    return customs.dispatch(run, deck, sh, name, args, image)
