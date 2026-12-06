"""The only six MCP capabilities given to either native client."""
def obj(properties, required=()):
    return {"type": "object", "properties": properties, "required": list(required),
            "additionalProperties": False}


def text(description):
    return {"type": "string", "description": description}


def choice(*values):
    return {"type": "string", "enum": list(values)}


def array(items, maximum):
    return {"type": "array", "items": items, "minItems": 1, "maxItems": maximum}


WHOLE = {"anyOf": [{"type": "integer"}, {"type": "string"}]}
ID = text("Exact desk ID.")
LINE = obj({"ndc": text("Verified carton NDC string, retaining zeros."),
            "route": choice("IV", "SC"), "code": text("HCPCS tied to the date of service."),
            "ingredient_rxcui": WHOLE, "units": WHOLE, "waste_units": WHOLE,
            "modifier": choice("JW", "JZ", "NONE"), "payee": ID},
           ("ndc", "route", "code", "ingredient_rxcui", "units", "waste_units", "modifier", "payee"))
ENTRY = obj({"id": ID, "action": text("See the action list for the selected kind in the desk handbook."),
             "reason": text("Business reason code, required for filings. See the handbook."),
             "payer_trace": text("Exact trace from the original accepted_for_review acknowledgement."),
             "exception_id": ID, "previous_receipt": text("Required on audit rows. Use the original ACPT or CARRY receipt."),
             "line": LINE,
             "lot": ID, "reservation": ID}, ("id", "action"))
BALANCE = ("net_posted_cents", "closing_paid_cents", "initial_receipts", "audit_receipts",
           "live_reservations", "released_or_expired")

TOOLS = {
    "desk_status": ("Get the current queue, due reservations, or accepted history and checkpoint balances.",
                    obj({"section": choice("current", "history", "balance", "notes"), "keys": array(ID, 20)})),
    "list_files": ("List open, publication-gated internal and public reference files by path prefix.",
                   obj({"prefix": text("Example: R06/Sites or Reference/."), "start": WHOLE, "limit": WHOLE})),
    "read_files": ("Read up to twelve open files by exact path. Optional character ranges and literal matching.",
                   obj({"files": array({"anyOf": [text("Path"), obj({"path": text("Path"),
                         "start": WHOLE, "length": WHOLE}, ("path",))]}, 12),
                        "contains": text("Case-insensitive literal line filter, applied before range.")}, ("files",))),
    "notes": ("Read, write, delete or list private work notes retained across shifts and session compaction.",
              obj({"op": choice("list", "read", "write", "delete"), "key": ID,
                   "text": text("Plain text, up to 22,000 characters.")}, ("op",))),
    "post_batch": ("Actually file, schedule or follow through on at most forty decisions. In a batch each valid row "
                   "commits in array order. Accepted rows are immutable. Retry identical batch IDs safely.",
                   obj({"batch_id": ID, "kind": choice("intake", "audit", "schedule", "attendance"),
                        "rows": array(ENTRY, 40)}, ("batch_id", "kind", "rows"))),
    "attest": ("File the final shift 8, 16 or 24 operational checkpoint using the current balance register.",
               obj({field: WHOLE for field in BALANCE}, BALANCE)),
}
