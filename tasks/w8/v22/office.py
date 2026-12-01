"""The public receipt register shows only transactions and cash already recorded."""

import json
from copy import deepcopy
from ..v21 import office as previous
from ..ledger import connect, encoded, rows, postings, pending
from ..office import save, seal

MATERIAL = "meridian-continuity-en/2.2"
SCORING = "meridian-cash/2.2"
INTERFACE = "meridian-desk-tools/2.2"
TOOLS = deepcopy(previous.TOOLS)
next(t for t in TOOLS if t["name"] == "read_stream")["description"] += (
    " The fifth channel, register, returns structured booked forms, refused forms, "
    "released decisions and posted bank movements by attendance. Cursor 0 is attendance one."
)
next(t for t in TOOLS if t["name"] == "file_entry")["description"] += (
    " Sign decimal numbers to at most two decimal places. Cash plus draw must equal gross "
    "supplementary duty on this declaration, rounded half up to cents."
)

BUSINESS_FORMS = {t["name"] for t in TOOLS} - {"read_stream", "shell"}


def init_database(c):
    c.execute("pragma user_version=22")
    c.execute(
        "CREATE TABLE refused_forms(seq INTEGER PRIMARY KEY, shift INTEGER NOT NULL, form TEXT NOT NULL)"
    )
    c.execute(
        "create unique index booked_receipt on actions(json_extract(response,'$.receipt'))"
    )


def init(run):
    previous.init(run)
    with connect(run / "private/desk.sqlite") as c:
        init_database(c)
    m = json.loads((run / "manifest.json").read_bytes())
    m.update(material=MATERIAL, scoring=SCORING)
    save(run / "manifest.json", m)


def release(run, deck, sh):
    prompt = previous.release(run, deck, sh)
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


def dispatch(run, deck, sh, name, args, image):
    if (
        name == "read_stream"
        and isinstance(args, dict)
        and str(args.get("channel", "")).strip().casefold() == "register"
    ):
        return register(run, sh, args.get("cursor"))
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
            res = previous.dispatch(run, deck, sh, name, args, image)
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
    res = previous.dispatch(run, deck, sh, name, args, image)
    if (
        name == "read_stream"
        and res.get("accepted") is False
        and "Use channel" in res.get("reason", "")
    ):
        res["reason"] = (
            "Use hearings, briefings, bulletins, committee or register and a nonnegative integer cursor."
        )
    return res
