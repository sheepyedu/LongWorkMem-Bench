"""Public MCP schemas and the matching dependency-free validator."""

from .scenario import OPERATING, PORTALS, UPGRADES, WEEKS, WINDOWS, wire
from .vault import CHANNELS

TOOLS_EDITION = "metroflow-tools/1.2"


def string(enum=None, limit=256):
    schema = {"type": "string", "minLength": 1, "maxLength": limit}
    return schema if enum is None else {**schema, "enum": list(enum)}


def integer(low, high):
    return {"type": "integer", "minimum": low, "maximum": high}


def array(item, limit, minimum=0):
    return {"type": "array", "items": item, "minItems": minimum, "maxItems": limit, "uniqueItems": True}


def obj(fields, required=()):
    return {"type": "object", "properties": fields, "required": list(required), "additionalProperties": False}


def tool(name, description, fields, required=()):
    return {"name": name, "description": description, "inputSchema": obj(fields, required)}


STATION = string(limit=8)
LINE = string(limit=16)
CHANGE = obj({
    "op": string(("line", "retire_track", "portal", "interchange")),
    "line": LINE, "path": array(STATION, 42), "loop": {"type": "boolean"},
    "a": STATION, "b": STATION, "portal": string(PORTALS), "station": STATION,
}, ("op",))
TRAIN_ORDER = obj({
    "line": LINE, "trains": array(string(limit=8), 32), "cars": integer(0, 3),
    "bias": string(("forward", "reverse", "even")), "station": STATION,
    "gate": string(("open", "meter")),
    "short": obj({"a": STATION, "b": STATION, "trains": integer(1, 30)}, ("a", "b", "trains")),
    "express_stops": array(STATION, 42, 2),
})


TOOLS = {t["name"]: t for t in (
    tool("network_snapshot", "Read the open map and current inventory. Full detail adds tracks, live train positions and station gate state.", {
        "detail": string(("summary", "full")), "district": string(("C", "N", "S", "E")),
    }),
    tool("query_metro_vault", "Read released city records. Use record_id alone for a document or search with ref, channel and q. Exact refs include Canal/Portal, Calendar/Restrictions, and NUMBAT/AM/housing.", {
        "record_id": string(limit=80), "ref": string(limit=110), "q": string(limit=140), "channel": string(CHANNELS),
        "limit": integer(1, 24), "offset": integer(0, 30_000),
    }),
    tool("edit_topology", "PLAN only. Batch actions: line needs line and ordered path (optional loop; C03–E01 uses its sole commissioned portal or requires portal if there is a choice); retire_track needs a and b; portal needs portal; interchange needs station.", {
        "actions": array(CHANGE, 32, 1),
    }, ("actions",)),
    tool("dispatch_trains", "PLAN, AM, PM and EVENT. Submit an atomic batch of line assignments or station gate orders. Use the physical train IDs in the roster. Enter trains=[] to clear a line.", {
        "orders": array(TRAIN_ORDER, 60, 1),
    }, ("orders",)),
    tool("preview_network", "Validate a draft without advancing time. Read open routes, turns, junctions and nominal capacity. Use access_from to list reachable passenger stops for selected open origins and assigned trains with no track access.", {
        "actions": array(CHANGE, 32), "orders": array(TRAIN_ORDER, 60), "access_from": array(STATION, 42, 1),
    }),
    tool("weekly_telemetry", "Read observed service ledger by week and optionally by settled AM, PM or EVENT phase. Omit week for the active week's settled windows.", {
        "week": integer(1, WEEKS), "phase": string(OPERATING),
    }),
    tool("tactical_notes", "List, read, write, append or delete named notes that persist throughout the campaign. Length and offset page long notes.", {
        "action": string(("list", "read", "write", "append", "delete")), "page": string(limit=240),
        "content": {"type": "string", "maxLength": 1_000_000}, "offset": integer(0, 1_000_000_000),
        "length": integer(1, 60_000),
    }, ("action",)),
    tool("commit_window", "Seal the given open window. In REVIEW of Weeks 1–15 include one upgrade: line, tunnels, carriages, interchange or express. In the final REVIEW and other windows send just window. Yield after a successful seal.", {
        "window": integer(1, WINDOWS), "upgrade": string(UPGRADES),
    }, ("window",)),
)}


def validate(value, schema, label="arguments"):
    kind = schema["type"]
    if type(value) is not {"object": dict, "integer": int, "string": str, "array": list, "boolean": bool}[kind]:
        return f"{label} must be a JSON {kind}."
    if "enum" in schema and value not in schema["enum"]:
        return f"{label} must be one of: {', '.join(schema['enum'])}."
    if kind == "object":
        props = schema["properties"]
        unknown = sorted(set(value) - set(props))
        missing = set(schema["required"]) - set(value)
        if unknown:
            return f"Unknown field in {label}: {unknown[0]}."
        if missing:
            return f"Missing field in {label}: {min(missing)}."
        for key in sorted(value):
            if error := validate(value[key], props[key], f"{label}.{key}"):
                return error
    elif kind == "integer" and not schema["minimum"] <= value <= schema["maximum"]:
        return f"{label} must be between {schema['minimum']} and {schema['maximum']}."
    elif kind == "string" and not schema.get("minLength", 0) <= len(value) <= schema["maxLength"]:
        return f"{label} has an invalid length."
    elif kind == "array":
        if not schema["minItems"] <= len(value) <= schema["maxItems"]:
            return f"{label} needs {schema['minItems']}–{schema['maxItems']} items."
        for index, member in enumerate(value):
            if error := validate(member, schema["items"], f"{label}[{index}]"):
                return error
        if len({wire(member) for member in value}) != len(value):
            return f"{label} requires distinct items."
    return None
