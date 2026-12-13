"""English tools advertised to the South seat."""

from .cards import TAGS, VERDICTS


def choice(*values):
    return {"type": "string", "enum": list(values)}


def tool(name, description, properties, required=()):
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


STRING = {"type": "string"}
TOOLS = (
    tool(
        "look",
        "Inspect the current table, South's hand and the current docket.",
        {"scope": choice("table", "hand", "docket")},
    ),
    tool(
        "archive",
        "List issued documents by prefix or read a released path. "
        "Offsets count names in a list and Unicode characters in a document.",
        {
            "op": choice("list", "read"),
            "path": STRING,
            "prefix": STRING,
            "offset": {"type": "integer", "minimum": 0},
        },
        ("op",),
    ),
    tool(
        "notes",
        "Keep personal notes throughout all sittings. Writing replaces "
        "the entire named note. Slashes may group notes by period or subject.",
        {
            "op": choice("list", "read", "write", "delete"),
            "name": STRING,
            "text": STRING,
        },
        ("op",),
    ),
    tool(
        "act",
        "Play one card from your hand, claim no legal play, volunteer "
        "as prophet, or answer the pending ruling. Historical rulings must "
        "identify the reference epoch printed on the docket.",
        {
            "op": choice(
                "play",
                "declare_no_play",
                "declare_prophet",
                "judge",
                "judge_cycle",
                "judge_retro",
            ),
            "card_id": STRING,
            "tag": choice(*TAGS),
            "verdict": choice(*VERDICTS, "pass", "fail"),
            "epoch_ref": {"type": "integer", "minimum": 1, "maximum": 24},
        },
        ("op",),
    ),
)
