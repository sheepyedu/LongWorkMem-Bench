"""Public English seat instructions and the complete dynamic tool catalogue."""

from tasks.s4.tools import spec
from .catalog import EDITION, PREVIOUS_EDITION
from .library import RULES
from .reserves import GUIDE, GUARDS, SUPPORT

S = {"type": "string"}
ORIGINAL_BRIEF = (
    "You captain the You seat at the Apex Draft Invitational. Play to win this three-game tournament through the supplied league tools. "
    + RULES
    + "\n"
    + GUIDE
)
BRIEF_EDITION = "named-receipts-1"
RECEIPT_KEY_BRIEF = (
    ORIGINAL_BRIEF
    + "\nReserve receipt key: contact is [dive_file, runner_file] after mirroring. Compare screen with the first entry and intercept with the second. stopped is [dive_waves, runner_waves]. Add both stopped entries to barrier_waves and sustain_waves for the total. earned_gold is the award before eligibility; eliminated main rosters receive zero. Qualifying tick 2 is a sample. Finals contact occurs at the announced tick (3 to 7); preserve the starting files and both velocities."
)


BRIEF = (
    ORIGINAL_BRIEF
    + """
Finals contact is announced at tick 3 through 7. Qualifying ticks 0 through 2 are samples. Track each venue independently; only apply its own refit. Retrieve a league file with archive(op="read", path=...) and a personal note with notes(op="read", name=...). You can keep a named note per venue and append observations with notes.
In finals, check reserve_order_status after prep. Closing without an order forfeits that venue. The settlement reports submitted_file, contact_file and stopped_waves separately for dive (screen) and runner (intercept). total_waves includes both lanes, barrier and sustain. credited_gold is the amount deposited in the main team's bank."""
)


def recorded_brief(meta):
    if meta["edition"] == PREVIOUS_EDITION:
        if meta.get("briefing") is None:
            return ORIGINAL_BRIEF
        if meta["briefing"] == "receipt-key-1":
            return RECEIPT_KEY_BRIEF
    elif meta["edition"] == EDITION and meta.get("briefing") == BRIEF_EDITION:
        return BRIEF
    raise ValueError("Unknown seat briefing")


PREVIOUS_TOOLS = [
    spec(
        "reserve",
        "Deploy the travelling reserve squad before a Game 3 lock. Both files are 0..6 (wrap). Use the venue's qualifying track and scoped refit.",
        {
            "screen": {"type": "integer", "minimum": 0, "maximum": 6},
            "intercept": {"type": "integer", "minimum": 0, "maximum": 6},
            "barrier": {"type": "string", "enum": list(GUARDS)},
            "sustain": {"type": "string", "enum": list(SUPPORT)},
        },
        ["screen", "intercept", "barrier", "sustain"],
    ),
    spec(
        "look",
        "Read your current roster, store, unspent offers, previous result and public ticker.",
        {},
    ),
    spec(
        "scout",
        "Visit one living rival by exact player name. Two visits per window, no stored snapshots.",
        {"player": S},
        ["player"],
    ),
    spec(
        "archive",
        "List released paths (optional prefix) or read one exact path. Up to four reads each round; opening-window manuals are free.",
        {"op": {"type": "string", "enum": ["list", "read"]}, "path": S},
        ["op"],
    ),
    spec(
        "prep",
        "Apply ordered arrays, then inspect the refreshed roster/store. Commands: [buy,slot], [sell,id], [roll], [buy_xp], [place,id,row,col], [swap,id,id], [bench,id], [combine_equip,part,part,id], [equip,item,id], [pick_augment,name], [pick_anvil,part]. Numeric arguments may be decimal strings. Slots and coordinates are zero-based. Only completed locker items can be equipped; loose parts must be paired with combine_equip. Buy returns surviving IDs after merges. Read its receipt before placing a new unit. First invalid order stops that batch; previous successes stand.",
        {"actions": {"type": "array", "items": {"type": "array", "items": S}}},
        ["actions"],
    ),
    spec(
        "notes",
        "List/read/write your own persistent notes. Write replaces one named entry.",
        {"op": S, "name": S, "text": S},
        ["op"],
    ),
    spec(
        "ready",
        "Lock the current board and resolve this window. No further orders until the next user turn.",
        {},
    ),
]

DESCRIPTIONS = {
    "notes": "List or read named notes. Write replaces a note; append adds text on a new line or starts a new note. Both require name and text.",
    "ready": "Lock the board and settle this window. In G3 an unsubmitted reserve order earns zero waves at this venue. Ending your turn also locks the board.",
}
TOOLS = [
    tool | {"description": DESCRIPTIONS.get(tool["name"], tool["description"])}
    for tool in PREVIOUS_TOOLS
]


def recorded_tools(meta):
    return PREVIOUS_TOOLS if meta["edition"] == PREVIOUS_EDITION else TOOLS
