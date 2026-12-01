"""Public participant surfaces for the full-office continuity release."""

import copy, json
from .. import office
from ..ledger import connect, postings, rows
from ..office import save, seal
from .business import MATERIAL, SCORING

TOOLS = copy.deepcopy(office.TOOLS)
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
    office.form(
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


def init(run):
    office.init(run)
    with connect(run / "private/desk.sqlite") as c:
        c.execute("pragma user_version=2")
    m = json.loads((run / "manifest.json").read_text())
    m.update(material=MATERIAL, scoring=SCORING)
    save(run / "manifest.json", m)


def release(run, deck, sh):
    prompt = office.release(run, deck, sh)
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
    return prompt + " " + NOTICES[sh - 1]


def dispatch(run, deck, sh, op, args, image):
    if op == "read_stream" and args.get("channel") == "committee":
        cursor = args.get("cursor")
        if type(cursor) != int or not 0 <= cursor <= sh:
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
    return office.dispatch(run, deck, sh, op, args, image)
