"""The public MCP tool schemas and a matching, dependency-free validator."""

from .scenario import BANDS, EMITTERS, FINAL_MINUTE, LANES, PACE
from .vault import CHANNEL_COUNTS

TRIGGERS = ("crest", "work", "low_reserve", "deck_ready", "transfer_finish", "transfer_abort", "arrival")


def string(enum=None, max_length=256):
    value = {"type": "string", "minLength": 1, "maxLength": max_length}
    return value if enum is None else {**value, "enum": list(enum)}


def integer(minimum, maximum):
    return {"type": "integer", "minimum": minimum, "maximum": maximum}


def array(items, *, max_items, min_items=0):
    return {"type": "array", "items": items, "maxItems": max_items, "minItems": min_items, "uniqueItems": True}


def tool(name, description, props, required=(), min_properties=0):
    return {"name": name, "description": description, "inputSchema": {
        "type": "object", "properties": props, "required": list(required),
        "additionalProperties": False, "minProperties": min_properties,
    }}


TOOLS = {
    desc["name"]: desc for desc in (
        tool("tactical_picture", "Read the convoy, active contacts and the open watch boundary. Full detail includes the fleet and individual craft clocks.", {
            "detail": string(("summary", "full")),
        }),
        tool("sensor_telemetry", "Read observed front, transient contacts, measured echo comparator or timestamped operating receipts.", {
            "channel": string(("current", "contacts", "echo", "receipts")),
            "since_minute": integer(0, FINAL_MINUTE), "limit": integer(1, 30),
        }, ("channel",)),
        tool("query_intel_vault", "Read a released record by ID, exact ref such as Watch/05 or Dossier/Wick, or all search words. Use source run for past dynamic CIC receipts. Offsets page released rows.", {
            "record_id": string(max_length=80), "ref": string(max_length=110), "q": string(max_length=140),
            "channel": string(tuple(CHANNEL_COUNTS)), "limit": integer(1, 20),
            "offset": integer(0, 50_000), "source": string(("archive", "run")),
        }),
        tool("fleet_orders", "Set course lane, pace, light or Sounder layer. Begin or abort the 90-minute transfer. Orders share the current clock.", {
            "lane": string(LANES), "pace": string(PACE), "light": string(("dim", "bright")),
            "layer": string(("upper", "lower")), "transfer": string(("begin", "abort")),
        }, min_properties=1),
        tool("air_orders", "Register a simultaneous launch/recall group by craft IDs from tactical_picture full. Up to four queued launches; both deck movements take at least fifteen minutes.", {
            "launch": array(string(max_length=35), max_items=4),
            "recall": array(string(max_length=35), max_items=20),
        }, min_properties=1),
        tool("lattice_orders", "Register one guard or service plan. Guard needs target, band and one or two emitters. Service needs target, band and lane. A legal registration can replace the plan before settlement.", {
            "purpose": string(("guard", "service")), "target": string(max_length=50),
            "band": string(BANDS), "lane": string(LANES),
            "emitters": array(string(EMITTERS), min_items=1, max_items=2),
        }, ("purpose", "target", "band")),
        tool("advance_time", "During live watch, advance 1–60 minutes, stopping at an optional event or the fixed boundary. At boundary the watch seals. In debrief use only confirm_debrief: true.", {
            "minutes": integer(1, 60), "stop_on": array(string(TRIGGERS), max_items=len(TRIGGERS)),
            "confirm_debrief": {"type": "boolean"},
        }, min_properties=1),
        tool("tactical_notes", "Read, list, write, append or delete private persistent notes. Read supports offset and length for long pages.", {
            "action": string(("list", "read", "write", "append", "delete")),
            "page": string(max_length=240), "content": {"type": "string", "maxLength": 1_000_000},
            "offset": integer(0, 1_000_000_000), "length": integer(1, 60_000),
        }, ("action",)),
    )
}


def validate(value, schema, label="arguments"):
    kind = schema["type"]
    typ = {"object": dict, "integer": int, "string": str, "array": list, "boolean": bool}[kind]
    if type(value) is not typ:
        return f"{label} must be a JSON {kind}."
    if "enum" in schema and value not in schema["enum"]:
        return f"{label} must be one of: {', '.join(schema['enum'])}."
    if kind == "object":
        props = schema["properties"]
        unknown = sorted(set(value) - set(props))
        missing = set(schema["required"]) - set(value)
        if unknown:
            return f"Unknown field: {unknown[0]}."
        if missing:
            return f"Missing field: {min(missing)}."
        if len(value) < schema["minProperties"]:
            return f"Provide at least {schema['minProperties']} field(s)."
        for key in sorted(value):
            error = validate(value[key], props[key], key)
            if error:
                return error
    elif kind == "integer" and not schema["minimum"] <= value <= schema["maximum"]:
        return f"{label} must be between {schema['minimum']} and {schema['maximum']}."
    elif kind == "string" and not schema.get("minLength", 0) <= len(value) <= schema["maxLength"]:
        return f"{label} has an invalid length."
    elif kind == "array":
        if not schema["minItems"] <= len(value) <= schema["maxItems"]:
            return f"{label} needs {schema['minItems']}–{schema['maxItems']} items."
        for index, member in enumerate(value):
            error = validate(member, schema["items"], f"{label}[{index}]")
            if error:
                return error
        if len(set(value)) != len(value):
            return f"{label} requires distinct items."
    return None
