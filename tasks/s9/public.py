"""Only the player-facing tool schema and the English opening instructions."""


def spec(name, description, properties, required=()):
    return {
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": list(required),
            "additionalProperties": False,
        },
    }


TEXT = {"type": "string"}
ORDER = {
    "type": "object",
    "properties": {key: TEXT for key in ("op", "unit", "kind", "at", "to", "via")},
    "required": ["op"],
    "additionalProperties": False,
}
TRIGGER = {
    "type": "object",
    "properties": {
        "if": {"type": "string", "enum": ["spotted", "dry", "arrived"]},
        "at": TEXT,
        "kind": TEXT,
        "order": ORDER,
    },
    "required": ["if", "at", "order"],
    "additionalProperties": False,
}
TOOLS = [
    spec(
        "look",
        "Read the current arcade panel or a single socket. Dark sockets retain only their last contact time.",
        {"sector": TEXT},
    ),
    spec(
        "archive",
        "List available papers by prefix or read one exact path. Use byte offset for reading and row offset for listing. Six reads per window; opening manuals are exempt.",
        {
            "op": {"type": "string", "enum": ["list", "read"]},
            "path": TEXT,
            "prefix": TEXT,
            "offset": {"type": "integer", "minimum": 0},
        },
        ["op"],
    ),
    spec(
        "recon_scan",
        "Spend 12 optical cells (8 with matching chime) for an immediate live socket observation. Six-pulse cooldown.",
        {"sector": TEXT},
        ["sector"],
    ),
    spec(
        "commit_orders",
        "Seal this window and advance four pulses. Each order uses its applicable fields. Repeating the same seal is idempotent. A rejected individual order leaves its resources available to subsequent orders.",
        {
            "window": {"type": "integer", "minimum": 1, "maximum": 24},
            "orders": {"type": "array", "items": ORDER, "maxItems": 18},
            "triggers": {"type": "array", "items": TRIGGER, "maxItems": 3},
        },
        ["window", "orders"],
    ),
    spec(
        "notes",
        "List, read or replace your own persistent notebook entries.",
        {"op": {"type": "string", "enum": ["list", "read", "write"]}, "name": TEXT, "text": TEXT},
        ["op"],
    ),
]
TOOL_FIELDS = {t["name"]: frozenset(t["inputSchema"]["properties"]) for t in TOOLS}

BRIEF_V1 = """Play Blue in Dark Front, a fictional two-color arcade board. There are 24 windows of four pulses. Keep your Origin Loom online and release the rival Crown Spindle. Contest the lattice, keep your pieces connected and your presses productive, respond to changing club rulings and recover the board's valid transfers. A notebook may be available. Decisions take effect only through the seat tools. Use the opening packet and the released English papers; carry forward old observations when the board goes dark. Select and seal one batch in each window, then return control to the clock.

The board has seven mobile contest chassis plus a non-combat Harvester. Trooper tags Striker, Striker tags Siege and wheels, Vanguard tags Trooper, Siege tags Vanguard, Detector reveals Wraith, Wraith tags Vanguard. Scouts read field plates. Each identifier names a piece or a coupled stack. Their published costs, counters and drive rates are in the manual. Each core or factory can enroll a piece. Harvesters build at their current friendly socket. Formation exchanges and movement continue between orders.

Examples of independent orders are {"op":"move","unit":"b06","to":"N4"}, {"op":"attack_move","unit":"b24","to":"C5","via":"X1"}, {"op":"build","unit":"b02","kind":"Rig"}, {"op":"train","at":"C2","kind":"Striker"}, {"op":"research","kind":"Field Logistics"}, {"op":"claim_drop","to":"C4"}, {"op":"evacuate","unit":"b06"} and {"op":"clear","unit":"b06"}. Use your actual live IDs. hold anchors the piece. reroute_supply moves it via a named socket. A selector such as @C5:Striker addresses all your matching pieces there. @all:Vanguard selects the chassis across the board. With Signal Spoofing, either side can place an eight-pulse mirror plate using mirror and to for 125 alloy and 25 flux. Check the applicable club rulings for protected service. A Satellite is a prepaid factory and rig on a free mesh socket. Its 1,800 alloy and 900 flux include 1,500/790 in press credit. Quantized clearing-wheel readings count cumulative minted bins and circulating bins at acquisition. An interrupt such as {"if":"spotted","at":"C4","kind":"Siege","order":{"op":"move","unit":"b06","to":"C3"}} tests only your live sight and expires after this window. Empty orders run the clock. Press and research charges are paid on acceptance. Review the seal receipt for individual errors."""


# The original string remains available to verify the enrolled /1 sessions byte for byte.
BRIEF = (
    BRIEF_V1
    .replace(', {"op":"claim_drop","to":"C4"}', '')
    .replace('"unit":"b06","to":"N4"', '"unit":"b06","to":"N3"')
    .replace('"if":"spotted","at":"C4"', '"if":"spotted","at":"C3"')
    + "\n\nThe claim_drop order takes a destination in to. The booking desk locks the first filing it accepts. "
      "The reception register identifies the one filed socket and records a delivery only when the crate arrives. "
      "Read each sealed order next to its result. The northern reel counts individual pulses. "
      "On the final seal, terminal_panel contains the last four pulses and the closing Blue readings. "
      "Use their observation time when reporting the outcome."
)
