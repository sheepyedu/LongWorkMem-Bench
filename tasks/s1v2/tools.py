"""The six participant dynamic tool schemas."""
def spec(name, description, properties=None, required=()):
    return dict(name="s1v2_"+name, description=description, inputSchema=dict(type="object", properties=properties or {}, required=list(required), additionalProperties=False))

SPECS = [
    spec("desk_status", "Current window, requested teams, charter and requested headquarters receipts."),
    spec("warehouse_board", "Shared finite lot inventory, calibration ledger, dispatch history, standard capacities and dated slips. Opening roster is available only at local Shift 1."),
    spec("inbox_list", "List unlocked message metadata only, with pagination.", {
        "scope": {"type":"string", "enum":["current_district","league_wide","all"]},
        "shift":{"type":"integer"}, "channel":{"type":"string"}, "offset":{"type":"integer"}, "limit":{"type":"integer"}}),
    spec("inbox_read", "Read full messages and attached calibration/logistics sheets. At most ten doc IDs.", {"ids":{"type":"array","items":{"type":"string"},"minItems":1,"maxItems":10}}, ("ids",)),
    spec("notes", "Persistent participant notebook; never automatically appended to prompts.", {
        "action":{"type":"string","enum":["list","read","write","append","delete"]}, "key":{"type":"string"}, "text":{"type":"string"}}, ("action",)),
    spec("submit_window", "Validate and seal this window once. Errors leave state unchanged; retry corrected forms.", {
        "orders":{"type":"object","additionalProperties":True}, "register":{"type":"object","additionalProperties":True},
        "verify":{"type":"array","items":{"type":"string"}}, "quarantine_lots":{"type":"array","items":{"type":"string"}}, "note":{"type":"string"}}),
]
