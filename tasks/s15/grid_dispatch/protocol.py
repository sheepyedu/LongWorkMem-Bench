"""MCP JSON contracts and strict, user-facing dispatch normalization."""

from copy import deepcopy
import math
import re

from .pressure import ENERGY_CAP_LIMIT_MW, RESERVE_MIN, RESERVE_MAX
from .domain import BUS_NAMES, OFO_CORRIDORS, PHASES, RIVALS, STORAGE, WIRES, ZONES, wire

TABLES = {
    "meteo_forecast_actual": 4400, "grid_load_lmp_history": 4000,
    "asset_line_hydro_logs": 3000, "rival_bids_outages": 2200,
    "fuel_pipeline_bulletins": 1736, "iso_manuals_directives": 1300,
}
THERMAL = ("Nuc-1", "Nuc-2", "Gas-1", "Gas-2", "Gas-3", "Gas-4")
STORE = tuple(x.name for x in STORAGE)
GENCO = tuple(x[0] for x in RIVALS)
PHASE_ALIAS = {"deep night": "night", "noon": "midday", "evening": "peak", "late": "peak"}
SCOPES = ("overview", "nodes", "fleet", "storage", "finance", "network", "forecast", "debrief", "market")
SIGNALS = ("north_wind_shortfall_pct", "temperature_c", "corridor_capacity_pct", "line_loading_pct", "system_demand_mw", "storage_soc_pct", "zone_demand_mw")


class ContractError(ValueError):
    pass


def obj(properties, *required, extra=False):
    out = {"type": "object", "properties": properties, "additionalProperties": extra}
    if required:
        out["required"] = list(required)
    return out


def enum(*values):
    return {"type": "string", "enum": list(values)}


def number(lo, hi):
    return {"type": "number", "minimum": lo, "maximum": hi}


def integer(lo, hi):
    return {"type": "integer", "minimum": lo, "maximum": hi}


def array(item, size, min_size=0):
    return {"type": "array", "items": item, "maxItems": size, "minItems": min_size}


STRING = {"type": "string", "maxLength": 240}
BOOL = {"type": "boolean"}
ANY_MW = number(0, 1000)
SIGNED_MW = number(-1000,1000)
UNIT = obj({"online": BOOL, "target_mw": ANY_MW}, "online")
ACTION_FIELDS = {
    "unit_commitment": obj({name: UNIT for name in THERMAL}),
    "storage_plan": obj({name: SIGNED_MW for name in STORE}),
    "spinning_reserve_pct": number(RESERVE_MIN, RESERVE_MAX),
    "reserve_caps_mw": obj({name: number(0, 300) for name in THERMAL}),
    "storage_ceiling_pct": obj({name: number(0, 100) for name in STORE}),
    "response_daily_mwh": obj({zone: number(0, 4500) for zone in ZONES}),
    "line_caps": obj({name: number(.55,1) for name in WIRES}),
    "preventive_n1": BOOL,
    "demand_response": obj({name: ANY_MW for name in BUS_NAMES}),
}
BLOCK = obj(ACTION_FIELDS)
HEDGE = obj({"corridor": enum(*OFO_CORRIDORS), "volume_mmbtu_per_day": number(1,240_000)},
            "corridor", "volume_mmbtu_per_day")
ENERGY_CAP = obj({"zone": enum(*ZONES), "phase": enum(*PHASES),
                  "mw": number(1, ENERGY_CAP_LIMIT_MW)}, "zone", "phase", "mw")
CLAIM = obj({"genco_id": enum(*GENCO), "claim_id": STRING, "evidence_record_ids": array(STRING,8,1)},
            "genco_id", "claim_id", "evidence_record_ids")
MAINTENANCE = obj({"asset": enum(*THERMAL, *WIRES), "day": integer(1,365), "start_hour": integer(0,23)},
                  "asset", "day")
CONTINGENCY = obj({"when": obj({"signal": enum(*SIGNALS), "ref": STRING,
                               "op": enum("gte","lte"), "threshold": number(-70,9000)},
                              "signal","op","threshold"),
                   "do": BLOCK}, "when","do")
SCHEDULE = obj({
    "window": integer(1,60),
    "request_id": STRING,
    "default": BLOCK,
    "phases": obj({label: BLOCK for label in PHASES}),
    "overrides": array(obj({"day": integer(1,365), "phase": enum(*PHASES), "set": BLOCK}, "day","phase","set"), 28),
    "minimum_water_pct": obj({name: number(0,100) for name in STORE[:2]}),
    "market_and_hedges": obj({"gas_forwards": array(HEDGE,2), "energy_caps": array(ENERGY_CAP,12), "mitigations": array(CLAIM,8)}),
    "maintenance_orders": array(MAINTENANCE,5),
    "contingencies": array(CONTINGENCY,4),
})


TOOLS = {
    "grid_status": ("Inspect the current operator panel, equipment, topology, forecast, market, finance or closed settlements. A handover opens the next window.",
                    obj({"scope": enum(*SCOPES), "window": integer(1,60)})),
    "query_vault": ("Search published desk records. Words are matched together; use channel, subject, kind, and target-date filters. A page contains up to 15 brief results.",
                    obj({"table": enum(*TABLES), "query": STRING,
                         "filters": obj({"kind": STRING, "entity": STRING, "zone": enum(*ZONES)}),
                         "day_from": integer(-89,365), "day_to": integer(-89,365),
                         "sort_by": enum("newest", "oldest", "relevance"), "page": integer(1,2000)})),
    "read_record": ("Fetch a published record by identifier. Large records may be read in consecutive character slices.",
                    obj({"record_id": STRING, "offset": integer(0,20000), "limit": integer(200,12000)}, "record_id")),
    "powerflow_preview": ("Dry-run draft_schedule using nominal ratings and published forecasts. Put window inside draft_schedule. A positive excess value means a limit is exceeded.",
                          obj({"draft_schedule": SCHEDULE, "day": integer(1,365), "phase": enum(*PHASES)}, "draft_schedule")),
    "submit_dispatch": ("Commit and settle the current window. The receipt confirms acceptance and identifies the scheduled next window. End the turn and wait for its handover before querying it.",
                        obj({"payload": SCHEDULE}, "payload")),
    "notes": ("List, read, write or delete private persistent notes. Notes are visible to this desk only.",
              obj({"op": enum("list","read","write","delete"), "name": STRING,
                   "text": {"type":"string","maxLength":24000}}, "op")),
}


def check(schema, value, path="arguments"):
    kind = schema.get("type")
    if kind == "object":
        if not isinstance(value, dict):
            raise ContractError(f"{path}: expected an object")
        for key in schema.get("required", ()):
            if key not in value:
                raise ContractError(f"{path}.{key}: required")
        for key, child in value.items():
            prop = schema["properties"].get(key)
            if prop is None and not schema.get("additionalProperties"):
                valid = ", ".join(schema["properties"])
                raise ContractError(f"{path}.{key}: unknown field. Allowed fields for {path}: {valid}")
            if prop is not None:
                check(prop,child,f"{path}.{key}")
    elif kind == "array":
        if not isinstance(value, list) or not schema.get("minItems",0) <= len(value) <= schema["maxItems"]:
            raise ContractError(f"{path}: expected an array of {schema.get('minItems',0)}–{schema['maxItems']} items")
        for i, item in enumerate(value):
            check(schema["items"],item,f"{path}[{i}]")
    elif kind == "string":
        if not isinstance(value,str) or len(value)>schema.get("maxLength", 10_000):
            raise ContractError(f"{path}: invalid text")
        if "enum" in schema and value not in schema["enum"]:
            raise ContractError(f"{path}: expected one of {', '.join(schema['enum'])}")
    elif kind in ("number","integer"):
        if type(value) not in ((int,) if kind=="integer" else (int,float)) or not (
            schema["minimum"]<=value<=schema["maximum"]
        ):
            raise ContractError(f"{path}: expected {kind} between {schema['minimum']} and {schema['maximum']}")
    elif kind == "boolean" and type(value) is not bool:
        raise ContractError(f"{path}: expected true or false")


def alias(raw, names):
    canon = lambda text: re.sub("[^a-z0-9]","", text.casefold())
    if not isinstance(raw,str):
        return raw
    simple = canon(raw)
    for text in names:
        key = canon(text)
        if simple == key or (text[:1] in "BL" and key[1:].isdigit() and
                             re.fullmatch(f"(?:{key[0]}|bus|line)0*{int(key[1:])}",simple)):
            return text
    return raw


def phase(raw):
    if isinstance(raw,str):
        return PHASE_ALIAS.get(raw.strip().lower(),raw.strip().lower())
    return raw


def merge(base, update):
    result = deepcopy(base)
    for key, value in update.items():
        if isinstance(result.get(key),dict) and isinstance(value,dict):
            result[key] = merge(result[key],value)
        else:
            result[key] = deepcopy(value)
    return result


def keys_with_aliases(data, valid, loc):
    if not isinstance(data,dict):
        return data
    result = {}
    for key, value in data.items():
        new = alias(key,valid)
        if new in result and result[new] != value:
            raise ContractError(f"{loc}.{new}: conflicting aliases")
        result[new] = value
    return result


def block_normalize(row):
    if not isinstance(row,dict):
        return row
    reference = {"unit_commitment": THERMAL, "storage_plan": STORE,
                 "line_caps": WIRES, "demand_response": BUS_NAMES,
                 "reserve_caps_mw": THERMAL, "storage_ceiling_pct": STORE}
    for label, names in reference.items():
        if label in row:
            row[label] = keys_with_aliases(row[label],names,label)
    return row


def normalize(payload):
    if not isinstance(payload,dict):
        raise ContractError("payload: expected an object")
    payload = deepcopy(payload)
    if len(wire(payload)) > 110_000:
        raise ContractError("Dispatch exceeds the 110 KB limit")
    if "default" in payload:
        block_normalize(payload["default"])
    if isinstance(payload.get("phases"),dict):
        out = {}
        for name, value in payload["phases"].items():
            use = phase(name)
            if use in out and out[use] != value:
                raise ContractError(f"Conflicting phases for {use}")
            out[use] = block_normalize(value)
        payload["phases"] = out
    if "minimum_water_pct" in payload:
        payload["minimum_water_pct"] = keys_with_aliases(payload["minimum_water_pct"],STORE[:2],"minimum_water_pct")
    for item in payload.get("overrides",()) if isinstance(payload.get("overrides"),list) else ():
        if isinstance(item,dict) and "phase" in item:
            item["phase"] = phase(item["phase"])
            block_normalize(item.get("set"))
    for item in payload.get("contingencies",()) if isinstance(payload.get("contingencies"),list) else ():
        if not isinstance(item,dict):
            continue
        block_normalize(item.get("do"))
        when = item.get("when")
        if isinstance(when,dict):
            signal = when.get("signal")
            refs = {"temperature_c":ZONES, "corridor_capacity_pct":OFO_CORRIDORS, "line_loading_pct":WIRES,
                    "north_wind_shortfall_pct": ("N",),"system_demand_mw": ("system",), "storage_soc_pct": STORE, "zone_demand_mw": ZONES}
            if isinstance(signal,str) and signal in refs:
                when["ref"] = alias(when.get("ref", {"north_wind_shortfall_pct":"N","system_demand_mw":"system"}.get(signal,"")), refs[signal])
                if when["ref"] not in refs[signal]:
                    raise ContractError(f"contingency {signal}: specify ref from {', '.join(refs[signal])}")
    for item in payload.get("maintenance_orders",()) if isinstance(payload.get("maintenance_orders"),list) else ():
        if isinstance(item,dict):
            item["asset"] = alias(item.get("asset"),(*THERMAL,*WIRES))
    market = payload.get("market_and_hedges")
    if isinstance(market,dict):
        for key, field, choices in (("gas_forwards","corridor",OFO_CORRIDORS),("mitigations","genco_id",GENCO)):
            for item in market[key] if isinstance(market.get(key),list) else ():
                if isinstance(item,dict):
                    item[field] = alias(item.get(field),choices)
    check(SCHEDULE,payload,"payload")
    return payload


def default_block():
    return {"unit_commitment": {}, "storage_plan": {}, "spinning_reserve_pct": 8.,
            "line_caps": {}, "preventive_n1": True, "demand_response": {}}


def expand(payload, start, stop, unit_names, capacities, storage_powers, dr_caps):
    overrides = {}
    for row in payload.get("overrides",()):
        day, name = row["day"],row["phase"]
        if not start<=day<stop:
            raise ContractError(f"Override day {day} is outside this window")
        if (day,name) in overrides:
            raise ContractError(f"Repeated override for D{day} {name}")
        overrides[day,name] = row["set"]
    prototypes = merge(default_block(), payload.get("default",{}))
    output = {}
    for day in range(start,stop):
        for name in PHASES:
            value = merge(merge(prototypes, payload.get("phases",{}).get(name,{})),overrides.get((day,name),{}))
            validate_values(value,unit_names,capacities,storage_powers,dr_caps)
            output[day,name] = value
    for rule in payload.get("contingencies",()):
        validate_values(rule["do"],unit_names,capacities,storage_powers,dr_caps)
    return output


def validate_values(row, unit_names, capacities, storage_powers, dr_caps):
    for key, value in row.get("unit_commitment",{}).items():
        mw = value.get("target_mw",0)
        if mw > capacities[unit_names.index(key)] or (not value["online"] and mw > 0):
            raise ContractError(f"{key}: target must be at most nameplate, and zero when offline")
    for key, value in row.get("storage_plan",{}).items():
        if abs(value) > storage_powers[STORE.index(key)]:
            raise ContractError(f"{key}: request exceeds nameplate power")
    for key, value in row.get("demand_response",{}).items():
        if value > dr_caps[BUS_NAMES.index(key)]:
            raise ContractError(f"{key}: request exceeds enrolled demand-response capacity")
