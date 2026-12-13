"""The eight capability schemas and shared strict JSON normalization."""

from .layout import RuleError
from .rules import BLOCKS, ITEMS, FLUIDS, PRIORITIES, QUADRANTS, ROUTES, WINDOWS, WAVES

def obj(props, required=()):
    return {"type":"object","properties":props,"required":list(required),"additionalProperties":False}

def arr(items, maximum=60, minimum=0):
    return {"type":"array","items":items,"minItems":minimum,"maxItems":maximum}

def string(limit=32, choices=()):
    return {"type":"string","maxLength":limit,**({"enum":list(choices)} if choices else {})}

def num(low,high):
    return {"type":"integer","minimum":low,"maximum":high}

BOOL={"type":"boolean"}
IDENT=string(32)
CELL=arr(num(0,47),2,2)
LAYERS=("terrain","structures","logistics","power","live_enemies")
CHANNELS=("ENGINEERING_MANUAL","GEO_HYDRO_SURVEY","METEO_GRADIENT","HOSTILE_AUTOPSY",
          "RADAR_CONTACT","LIVE_WAVE_TELEMETRY")
SECTIONS=("combat","logistics","power","industry","fortifications","operations")
PLACEMENT=obj({"id":IDENT,"kind":string(40,BLOCKS),"at":CELL,"ammo":IDENT,
               "priority":string(10,PRIORITIES),"enabled":BOOL},("id","kind","at"))
ROUTING=obj({"id":IDENT,"kind":string(20,ROUTES),"material":string(18,ITEMS+FLUIDS),
             "source":IDENT,"target":IDENT,"waypoints":arr(CELL,140),"priority":num(0,3),"shared":BOOL},
            ("id","kind","material","source","target","waypoints"))
POWER_LINK=obj({"node_id":IDENT,"targets":arr(IDENT,55,1),"grid_id":IDENT,"disconnect":BOOL},
               ("node_id","targets","grid_id"))
CONFIG=obj({"id":IDENT,"ammo":IDENT,"priority":string(10,PRIORITIES),"enabled":BOOL},("id",))
BUILD=obj({"place_blocks":arr(PLACEMENT,64),"lay_line":arr(ROUTING,40),"connect_power":arr(POWER_LINK,30),
           "deconstruct":arr(IDENT,80),"repair_routes":arr(IDENT,40),"configure":arr(CONFIG,65)})
TARGET=obj({"ids":arr(IDENT,50,1),"mode":string(10,PRIORITIES)},("ids","mode"))
BREAKER=obj({"grid_id":IDENT,"state":string(3,("ON","OFF"))},("grid_id","state"))
TACTICS=obj({"targeting":arr(TARGET,10),"toggle_breaker":arr(BREAKER,16),
             "overdrive_mend":arr(IDENT,12),"shed_loads":arr(IDENT,32),
             "emergency_wall":arr(PLACEMENT,8)})
TOOLS_PUBLIC={
    "inspect_sector": ("Inspect 1-4 Q01–Q16 map sectors. Select terrain, structures, logistics, power or live_enemies. "
                       "Each sector is 12×12; x is column, y is row. Read now for phase, stocks and current radar.",
                       obj({"sectors":arr(string(3,QUADRANTS),4,1),"layers":arr(string(16,LAYERS),5,1),"status":BOOL})),
    "query_codex": ("Read public reference pages, released surveys, weather, unlocked autopsies, current radar or settled reports. "
                    "For autopsies, a unit type such as SCOUT also resolves to its record. Use channel, record_id, optional keywords, offset and limit.",
                    obj({"channel":string(28,CHANNELS),"record_id":string(64),"keywords":string(85),
                         "offset":num(0,500),"limit":num(1,24)},("channel",))),
    "wave_telemetry": ("Inspect a settled wave. The default response is the overview. Request sections for ammunition, "
                       "damage, flow, power, actual consumption, event traces or construction. Paginate detailed events.",
                       obj({"wave":num(1,WAVES),"sections":arr(string(16,SECTIONS),6,1),
                            "limit":num(1,60),"offset":num(0,1500)})),
    "build_and_route": ("BUILD only. Apply one atomic batch. place_blocks, lay_line, connect_power, configure, "
                        "repair_routes and deconstruct in one call. Routes use the first and last FREE orthogonal tiles "
                        "beside the endpoints. Use [] for adjacent endpoints. Use priority 0 to serve first. "
                        "Deconstructions apply first, routes must be removed before their endpoint.",
                        BUILD),
    "preview_logistics_power": ("BUILD only. Inspect nominal route and connected power totals. Provide draft to "
                                "validate a construction batch against current inventory and BP before staging it.",
                                obj({"draft":BUILD})),
    "midwave_tactics": ("MID only. Change targeting, toggle a named physical circuit, shed a non-pump load, "
                        "overdrive an active mend projector once or spend up to 4 BP on emergency walls.",TACTICS),
    "tactical_notes": ("List, read, write or append persistent private notebook pages.",obj({
        "action":string(6,("list","read","write","append")),"page":string(80),"content":string(100_000)},("action",))),
    "commit_window": ("Seal exactly this open window and advance its deterministic step. Seal BUILD after staging "
                      "construction and MID after any tactics. Seal DEBRIEF after inspecting the wave.",
                      obj({"window_id":num(1,WINDOWS)},("window_id",))),
}


def normalize(value, schema, path="arguments"):
    kind=schema["type"]
    if kind=="object":
        if not isinstance(value,dict):
            raise RuleError(f"{path} must be a JSON object")
        required=set(schema["required"])
        properties=schema["properties"]
        if missing:=required-value.keys():
            raise RuleError(f"{path} is missing {', '.join(sorted(missing))}")
        if unknown:=value.keys()-properties.keys():
            raise RuleError(f"{path} has unknown fields {', '.join(sorted(unknown))}")
        return {key:normalize(item,properties[key],f"{path}.{key}") for key,item in value.items()}
    if kind=="array":
        if not isinstance(value,list) or not schema["minItems"]<=len(value)<=schema["maxItems"]:
            raise RuleError(f"{path} needs an array of length {schema['minItems']}–{schema['maxItems']}")
        return [normalize(item,schema["items"],f"{path}[{index}]") for index,item in enumerate(value)]
    if kind=="integer":
        if type(value) is float and value.is_integer():
            value=int(value)
        if type(value) is not int or not schema["minimum"]<=value<=schema["maximum"]:
            raise RuleError(f"{path} needs an integer in {schema['minimum']}–{schema['maximum']}")
    elif kind=="string":
        if not isinstance(value,str) or len(value)>schema["maxLength"]:
            raise RuleError(f"{path} needs a string of at most {schema['maxLength']} characters")
        if "enum" in schema and value not in schema["enum"]:
            raise RuleError(f"{path} needs one of {', '.join(schema['enum'])}")
    elif kind=="boolean" and type(value) is not bool:
        raise RuleError(f"{path} needs true or false")
    return value
