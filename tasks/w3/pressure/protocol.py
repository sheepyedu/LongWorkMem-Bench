"""Additional tax fields in the existing six operation contract."""
from tasks.w3.protocol import TOOLS as BASE, WHOLE, ID, array, choice, obj, text
from .book import KEYS, PROPERTIES
from .desk import EVIDENCE

TOOLS = dict(BASE)
description, shape = BASE["desk_status"]
TOOLS["desk_status"] = (
    description + " Find fiscal receipts and ledger balances via tax_history, or evaluate integer arithmetic via calculate.",
    obj({"section": choice("current", "history", "balance", "notes", "tax_history", "calculate"),
         "keys": array(ID, 20), "expressions": array(text("Integer arithmetic, roundc, min, max."), 40)}))
description, shape = BASE["list_files"]
TOOLS["list_files"] = (description + " At most 140 paths per page.", shape)
description, shape = BASE["post_batch"]
properties = dict(shape["properties"]["rows"]["items"]["properties"])
properties.update({k: text(f"Exact public fiscal field {k}.") for k in (*PROPERTIES, *EVIDENCE)})
properties.update(previous_receipt=text("Required on audit and tax_review rows. Use the original desk receipt."),
                  taxes=obj({key: WHOLE for key in KEYS}, KEYS),
                  remittance={"type": "array", "maxItems": 40, "items": obj(
                      {"ledger": text("AUTHORITY/ENTITY/COMPONENT"), "cents": WHOLE}, ("ledger", "cents"))})
TOOLS["post_batch"] = (
    description + " Fiscal FILE and AMEND rows use the Finance handbook and independent remittances.",
    obj({"batch_id": ID, "kind": choice("intake", "audit", "schedule", "attendance", "tax", "tax_review"),
         "rows": array(obj(properties, ("id", "action")), 40)}, ("batch_id", "kind", "rows")))
