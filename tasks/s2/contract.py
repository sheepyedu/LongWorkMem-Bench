"""Versioned JSON Schemas and validation shared by direct calls and both native runners."""
import math

from .scenario import CHEMS, MODES, OFFSETS, POOLS, PRODUCTS, RESISTS, TOOLS


class Invalid(ValueError):
    pass


def obj(properties, *required, extra=False):
    result = {"type": "object", "properties": properties, "additionalProperties": extra}
    if required:
        result["required"] = list(required)
    return result


def enum(values):
    return {"type": "string", "enum": list(values)}


def text(size=256, minimum=0):
    return {"type": "string", "minLength": minimum, "maxLength": size}


def number(lo, hi, kind="number"):
    return {"type": kind, "minimum": lo, "maximum": hi}


def integer(lo, hi):
    return number(lo, hi, "integer")


def array(item, maximum, minimum=0):
    return {"type": "array", "items": item, "maxItems": maximum, "minItems": minimum}


BOOL = {"type": "boolean"}
CHANNELS = ("FDC_SENSOR_STREAM", "WAFER_MAP_ARCHIVE", "MATERIAL_CLEANROOM",
            "TOOL_MAINT_SPEC", "ECN_SPEC_BULLETIN", "SHIFT_ENGINEER_LOG")
ROUTE = obj({step: array(enum(tools), len(tools), 1) for step, tools in POOLS.items()})
OFFSET = obj({name: number(-4, 4) for name in OFFSETS})
MATERIAL = obj({"chem": enum(CHEMS), "resist": enum(RESISTS)})
PROCESS = obj({"etch_state": enum(("standard", "conditioned")), "hold_after_litho": BOOL})
SETTINGS = obj({**MATERIAL["properties"], **OFFSET["properties"], "etch_state": PROCESS["properties"]["etch_state"]})
RETARGET = obj({"routing": ROUTE, "offsets": OFFSET})
MAINT_TOOLS = tuple(tool for tool in TOOLS if tool.startswith(("ETC", "CMP")))
ETCH_TOOLS = POOLS["ETCH"]
ORDERS = obj({
    "release_lots": obj({p: integer(0, 96) for p in PRODUCTS}),
    "routing_rules": obj({p: ROUTE for p in PRODUCTS}),
    "material_assign": obj({p: MATERIAL for p in PRODUCTS}),
    "recipe_offsets": obj({p: OFFSET for p in PRODUCTS}),
    "process": obj({p: PROCESS for p in PRODUCTS}),
    "schedule_pm": array(obj({"tool": enum(MAINT_TOOLS), "kind": enum(("routine", "overhaul")),
                              "in_hours": integer(0, 167)}, "tool"), 8),
    "seasoning": array(enum(ETCH_TOOLS), 3),
    "submit_pcn": array(text(32, 1), 2),
    "rework_lots": array(text(12, 1), 32),
    "release_holds": array(text(12, 1), 32),
    "retarget": obj({}, extra=RETARGET),
    "dispatch": enum(MODES),
    "release_span_hours": integer(1, 168),
    "release_delay_hours": integer(0, 72),
})
FACTORS = obj({
    **{step: array(enum(tools), 2, 2) for step, tools in POOLS.items() if len(tools) > 1},
    **{key: array(schema, 2, 2) for key, schema in SETTINGS["properties"].items()},
})
DOE = obj({"base_source": text(14, 1), "wafer_budget": integer(2, 8), "factors": FACTORS,
           "fixed_settings": SETTINGS, "fixed_routing": ROUTE, "probe_product": enum(PRODUCTS)},
          "base_source", "wafer_budget", "factors")
TOOLS_PUBLIC = {
    "fab_status": ("Read the opening dashboard, health, order balances, DOE reports, and document dispatches.",
                   obj({"include_wip": BOOL, "include_orders": BOOL, "view": enum(("all", "wip", "orders", "debrief")),
                        "page": integer(1, 400), "sprint": integer(1, 20)})),
    "search_vault": ("Find records in six channels, retrieve one ID or compare up to twelve released records.",
                     obj({"channel": enum(CHANNELS), "keywords": text(), "tool_id": enum(TOOLS),
                          "day_range": array(integer(-10000, 280), 2, 2), "record_id": text(48, 1),
                          "record_ids": array(text(48, 1), 12, 1), "page": integer(1, 1000),
                          "order": enum(("newest", "oldest"))})),
    "inspect_wafer_map": ("Compare released wafer maps, defect shares, actual routes, yield and disposition.",
                          obj({"lot_ids": array(text(16, 1), 16, 1)}, "lot_ids")),
    "design_split_lot_doe": ("Stage a budgeted two-level split. Four cells require at least four wafers.", DOE),
    "submit_fab_orders": ("Replace the staged manufacturing order after structural validation, before sealing.",
                          obj({"orders": ORDERS}, "orders")),
    "preview_capacity": ("Estimate nominal equipment loading and queue risks using staged or draft orders.",
                         obj({"draft_orders": ORDERS})),
    "tactical_notes": ("List, read, replace, or append text in the persistent operator notebook.",
                       obj({"action": enum(("list", "read", "write", "append")),
                            "page": text(96, 1), "content": text(262144)}, "action")),
    "commit_window": ("Seal and settle the current window. An identical retry returns the existing receipt.",
                      obj({"window_id": integer(1, 80)}, "window_id")),
}


def validate(schema, value, path="arguments"):
    kind = schema["type"]
    valid_types = {"object": dict, "array": list, "string": str, "integer": int,
                   "boolean": bool, "number": (int, float)}
    integer_float = kind == "integer" and type(value) is float and value.is_integer()
    if not integer_float and type(value) not in (valid_types[kind] if kind == "number" else (valid_types[kind],)):
        raise Invalid(f"{path} must be {kind}")
    if kind == "object":
        for key in schema.get("required", []):
            if key not in value:
                raise Invalid(f"{path}.{key} is required")
        for key, sub in value.items():
            rule = schema["properties"].get(key, schema["additionalProperties"])
            if rule is False:
                possible = ", ".join(schema["properties"])
                raise Invalid(f"{path}.{key} is unknown. Available fields: {possible}")
            if rule is not True:
                value[key] = validate(rule, sub, f"{path}.{key}")
    elif kind == "array":
        if not schema["minItems"] <= len(value) <= schema["maxItems"]:
            raise Invalid(f"{path} must contain {schema['minItems']} to {schema['maxItems']} values")
        for index, item in enumerate(value):
            value[index] = validate(schema["items"], item, f"{path}[{index}]")
    elif kind in ("number", "integer"):
        if not schema["minimum"] <= value <= schema["maximum"] or (type(value) is float and not math.isfinite(value)):
            raise Invalid(f"{path} must be from {schema['minimum']} to {schema['maximum']}")
    elif "enum" in schema:
        if value not in schema["enum"]:
            raise Invalid(f"{path} must be one of {', '.join(schema['enum'])}")
    elif kind == "string" and not schema["minLength"] <= len(value) <= schema["maxLength"]:
        raise Invalid(f"{path} must contain {schema['minLength']} to {schema['maxLength']} characters")
    return int(value) if integer_float else value
