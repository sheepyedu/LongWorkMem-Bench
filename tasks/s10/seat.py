"""Public English seat instructions and the complete dynamic tool catalogue."""

from tasks.s4.tools import spec
from .library import RULES

S = {"type": "string"}
BRIEF = (
    "You captain the You seat at the Apex Draft Invitational. Play to win this three-game tournament through the supplied league tools. "
    + RULES
)
TOOLS = [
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
        "Apply ordered arrays, then inspect the refreshed roster/store. Commands: [buy,slot], [sell,id], [roll], [buy_xp], [place,id,row,col], [swap,id,id], [bench,id], [combine_equip,part,part,id], [equip,item,id], [pick_augment,name], [pick_anvil,part]. Numeric arguments may be decimal strings. Slots and coordinates are zero-based. First invalid order stops that batch; previous successes stand.",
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
