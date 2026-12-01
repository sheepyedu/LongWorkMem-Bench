"""Public 2.1 customs declarations. Cash receipts accept commercial mistakes."""

from copy import deepcopy
from ..continuity import office
from ..ledger import amount, connect
from ..office import save, seal
from ..adjudication import decimal_value
import json

MATERIAL = "meridian-continuity-en/2.1"
SCORING = "meridian-cash/2.1.1"
TOOLS = deepcopy(office.TOOLS)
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


def init(run):
    office.init(run)
    with connect(run / "private/desk.sqlite") as c:
        c.execute("pragma user_version=21")
    m = json.loads((run / "manifest.json").read_text())
    m.update(material=MATERIAL, scoring=SCORING)
    save(run / "manifest.json", m)


release = office.release
INTERFACE = "meridian-desk-tools/2.1.2"


def dispatch(run, deck, sh, name, args, image):
    if name != "read_stream":
        return office.dispatch(run, deck, sh, name, args, image)
    channel = args.get("channel") if isinstance(args, dict) else None
    cursor = args.get("cursor") if isinstance(args, dict) else None
    names = {
        "hearing": "hearings",
        "briefing": "briefings",
        "bulletin": "bulletins",
        "committees": "committee",
    }
    channel = channel.strip().casefold() if isinstance(channel, str) else ""
    channel = names.get(channel, channel)
    if (
        channel not in ("hearings", "briefings", "bulletins", "committee")
        or type(cursor) is not int
        or cursor < 0
    ):
        return dict(
            accepted=False,
            reason="Use channel hearings, briefings, bulletins or committee and a zero-based nonnegative integer cursor.",
        )
    try:
        return office.dispatch(
            run, deck, sh, name, dict(channel=channel, cursor=cursor), image
        )
    except ValueError:
        return dict(
            accepted=False,
            reason="This page has not been released. Start at cursor 0 and follow next_cursor.",
        )
