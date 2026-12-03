"""Stable contents of a published movement across outbox retries and fleet upgrades."""
import json

LOCAL_STATE=frozenset(("report_delivered","partner_delivered","partner_receipt"))


def movement(document):
    return {name:document[name] for name in document.keys() if name not in LOCAL_STATE}


def serialized(document):
    return json.dumps(movement(document),sort_keys=True,separators=(",",":"))


def same_move(previous,current):
    if previous==current:
        return True
    return serialized(json.loads(previous))==current
