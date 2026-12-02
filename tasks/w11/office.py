"""Private business endpoint served over the launcher's pipes in the host-sim OCI role."""

import json
from pathlib import Path
import sys

from . import ledger, stream
from .outcomes import consequences


def specs():
    descriptions = {
        "shell": "Run a shell command in /work. Write under /work/out, /work/notes or /work/scratch. Read dated exhibits under /work/inbox.",
        "read_stream": "Read current oral testimony. Start at cursor 0 and continue at next_cursor.",
        ledger.ASK: "Ask one of three questions this window. Name the case or rule and your hypothesis.",
        ledger.VERIFY: "Use one of two external record requests. Select the holder and field.",
        ledger.PAY: "Post a payment or reclassification. A new reference is irrevocable.",
        ledger.FILE: "File a tax or warranty instrument. A new reference is irrevocable.",
        ledger.JUDGE: "Decide a current notice with cited documentary authority and the operative correction.",
        "statement": "Read booked instruments. The escrow statement shows a net balance.",
    }
    field_help = {
        "true_entity": "Service fulfiller for this case, as defined in the settlement charter.",
        "true_sku": "Canonical SKU code from the dated catalogue or engineering paper.",
        "target_account": "Bank destination in registered owner/account form.",
        "fulfilling_entity": "Service obligor on the filing.",
        "tax_entity": "Taxpayer responsible for the event being filed.",
    }
    result = []
    for name, fields in ledger.FIELDS_BY_TOOL.items():
        props = {}
        for key in fields:
            desc = {"type": "string"}
            if key in field_help:
                desc["description"] = field_help[key]
            if key == "ticket_or_rule_id":
                desc["description"] = (
                    "One exact released docket or document identifier."
                )
            if key == "reference":
                desc["description"] = (
                    "A new request identifier of your choice, unique across all windows. Reuse only when retrying identical arguments."
                )
            if key in ("cursor", "amount_usd"):
                desc = {"type": "integer", "minimum": int(key == "amount_usd")}
            if key in ("evidence_docs", "cited_docs"):
                desc = {"type": "array", "items": {"type": "string"}}
            if key == "corrected_routing":
                desc = {"type": "object", "additionalProperties": {"type": "string"}}
            if key in ledger.ENUMS:
                desc["enum"] = list(ledger.ENUMS[key])
            if key == "stance":
                desc["description"] = (
                    "Use APPROVE or REJECT_AND_FIX for a procedure or staff referral. Use CONTEST or CONCEDE for a proposed external adjustment."
                )
            if key == "corrected_routing":
                desc["description"] = (
                    "Use ticket_id for a staff referral. Use action from the charter glossary for a procedure or audit. For a concession also supply original_receipt and released_to."
                )
            if key == "party":
                desc["enum"] = list(
                    ("warehouse", "customer", "bank")
                    if name == ledger.VERIFY
                    else ("it_lead", "old_finance", "ma_legal", "eu_warehouse")
                )
            props[key] = desc
        result.append(
            {
                "name": name,
                "description": descriptions[name],
                "inputSchema": {
                    "type": "object",
                    "properties": props,
                    "required": list(fields),
                    "additionalProperties": False,
                },
            }
        )
    return result


def serve(db):
    for raw in sys.stdin:
        try:
            req = json.loads(raw)
            op = req["operation"]
            if op == "open":
                ledger.advance(db, req["window"])
                value = consequences(ledger.entries(db), req["window"])
            elif op == "close":
                value = ledger.seal(db, req["window"])
            elif op == "start":
                ledger.start(db)
                value = True
            elif op == "call":
                tool, args = req["tool"], req["args"]
                if tool == "read_stream":
                    ledger.validate(tool, args)
                    with ledger.db(db) as c:
                        if ledger.current(c) != req["window"]:
                            raise ValueError("Stream release changed")
                    value = stream.read(req["window"], **args)
                elif tool in ledger.REFERENCE_TOOLS + (ledger.ASK, "statement"):
                    value = ledger.dispatch(db, req["window"], tool, args)
                else:
                    raise ValueError("Unknown business tool")
            else:
                raise KeyError(op)
            result = {"ok": True, "result": value}
        except (ValueError, KeyError, TypeError) as error:
            result = {"ok": False, "error": str(error)}
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    serve(Path("/private/desk.sqlite"))
