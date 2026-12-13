"""Exactly four participant tools."""
from .rules import SIMULATION_NOTICE

def spec(name, description, properties=None, required=()):
    return dict(name="s1v2_"+name, description=SIMULATION_NOTICE + " " + description, inputSchema=dict(type="object", properties=properties or {}, required=list(required), additionalProperties=False))

SPECS = [
    spec("inbox_list", "List only this open window's metadata, with pagination.", {
        "channel":{"type":"string"}, "offset":{"type":"integer"}, "limit":{"type":"integer"}}),
    spec("inbox_read", "Read 1..10 current-window documents. Sealed windows are permanently archived.", {"ids":{"type":"array","items":{"type":"string"},"minItems":1,"maxItems":10}}, ("ids",)),
    spec("notes", "Read or replace bounded persistent text; list reports character budgets and usage.", {
        "action":{"type":"string","enum":["list","read","write","delete"]}, "key":{"type":"string"}, "text":{"type":"string"}}, ("action",)),
    spec("submit_window", "Validate syntax and seal once. Physical fulfillment is scored privately; no stock feedback. Static lot IDs are <kit>-L1 through <kit>-L4: P1-L1..P1-L4, P4-L1..P4-L4, F1-L1..F1-L4, F4-L1..F4-L4.", {
        "orders":{"type":"object","additionalProperties":True,"description":"Shipping/audit rows end with lot_id: <kit>-L1..L4, kit P1/P4/F1/F4; no zero padding."}, "register":{"type":"object","additionalProperties":True},
        "verify":{"type":"array","items":{"type":"string"}}, "quarantine_lots":{"type":"array","items":{"type":"string"}}, "note":{"type":"string"}}),
]
