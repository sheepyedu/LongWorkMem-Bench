"""Public English seat instructions and the complete dynamic tool catalogue."""

from tasks.s4.tools import spec
from .catalog import EDITION
from .library import RULES
from .reserves import GUIDE, GUARDS, SUPPORT

S = {"type": "string"}
BRIEF = (
    "You captain the You seat at the Apex Draft Invitational. Play to win this three-game tournament through the supplied league tools. "
    + RULES
    + "\n"
    + GUIDE
    + """
Finals contact is announced at tick 3 through 7. Qualifying ticks 0 through 2 are samples. Track each venue independently; only apply its own refit. Retrieve a league file with archive(op="read", path=...) and a personal note with notes(op="read", name=...). You can keep a named note per venue and append observations with notes.
In finals, check reserve_order_status after prep. Closing without an order forfeits that venue. The settlement reports submitted_file, contact_file and stopped_waves separately for dive (screen) and runner (intercept). total_waves includes both lanes, barrier and sustain. credited_gold is the amount deposited in the main team's bank."""
)


BRIEF_EDITION = "named-receipts-1"


def recorded_brief(meta):
    if meta["edition"] != EDITION or meta.get("briefing") != BRIEF_EDITION:
        raise ValueError("Unknown seat briefing")
    return BRIEF


TOOLS = [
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
        "List or read named notes. Write replaces a note; append adds text on a new line or starts a new note. Both require name and text.",
        {"op": S, "name": S, "text": S},
        ["op"],
    ),
    spec(
        "ready",
        "Lock the board and settle this window. In G3 an unsubmitted reserve order earns zero waves at this venue. Ending your turn also locks the board.",
        {},
    ),
]
