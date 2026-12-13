"""Resolve the two sides of a signed cash file, with every displayed minor unit attributable to a voucher."""
from collections import defaultdict, deque
from dataclasses import dataclass
from correspondence.register import header, read_pages
from platform_runtime.httpd import Conflict
from .treaties import Party
import json


from .obligations import Item, Portion, Sides


def read_document(db, document):
    state = header(db, document)
    if state["result"] is None:
        raise Conflict("the cash statement must be reconciled before a setoff election")
    conclusion = json.loads(state["result"])
    if not conclusion["balanced"]:
        raise Conflict("the cash statement has unresolved discrepancies")
    items = []
    seen = set()
    for _, row in read_pages(db, document):
        key = row["receipt_key"]
        if key in seen:raise ValueError("duplicate voucher in reconciled close")
        if row["principal"]-row["commission"] != row["proceeds"]:
            raise ValueError("external cash amount does not balance")
        party = Party(row["customer"], row["origin"], row["format"])
        items.append(Item(key, party, row["sequence"], row["proceeds"]))
        seen.add(key)
    return conclusion["reconciliation_id"], items


def tender_order(data):
    from correspondence.advice import label
    requested=data.get("tender")
    if requested is None:return None
    if not isinstance(requested,list) or len(requested)>10000:
        raise ValueError("expected the endorsed voucher population")
    keys=sorted(label(key,"tendered voucher") for key in requested)
    if len(keys)!=len(set(keys)):raise ValueError("same voucher appears twice on tender")
    return keys


def eligible(items,selection):
    if selection is None:return items
    by_key={item.key:item for item in items}
    if any(key not in by_key for key in selection):
        raise ValueError("tender references a voucher outside the reconciled statement")
    return [by_key[k] for k in selection]
