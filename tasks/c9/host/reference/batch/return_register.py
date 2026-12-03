"""Return committed carrier fences on the next collection visit."""
from hashlib import sha256
import json
from threading import Lock

from platform_runtime.httpd import Conflict
from platform_runtime.peer import PeerResponseError, post

desk_lock = Lock()


def collect(store, now, limit):
    row = store.connect().execute(
        "SELECT generation, handbacks FROM bulk_carrier_return WHERE id=1"
    ).fetchone()
    generation, encoded = row
    returns = json.loads(encoded)
    terms = {"partition": "booking.lifecycle", "now": now, "ttl": 60, "limit": limit}
    identity = json.dumps([generation, terms, returns], sort_keys=True, separators=(",", ":"))
    request = {**terms, "queue_hint": True, "filing": "B/" + sha256(identity.encode()).hexdigest(), "returns": returns}
    try:
        reply = post("DISPATCH", "/v1/shift-exchange", request)
    except PeerResponseError as error:
        if not error.operation_unavailable():
            raise
        if returns:
            post("DISPATCH", "/v1/confirm", returns)
        return generation, post("DISPATCH", "/v1/take", terms), False
    accounted = sorted(reply["closed"] + reply["reassigned"])
    if accounted != sorted(ticket["id"] for ticket in returns):
        raise Conflict("carrier did not account for every previous fence")
    return generation, reply["tickets"], reply.get("more_ready", False) is True


def record(db, generation, leased):
    returns = [{"id": ticket["delivery_id"], "lease": ticket["lease"]} for ticket in leased]
    changed = db.execute(
        "UPDATE bulk_carrier_return SET generation=generation+1, handbacks=? WHERE id=1 AND generation=?",
        (json.dumps(returns, separators=(",", ":")), generation),
    )
    if changed.rowcount != 1:
        raise Conflict("booking generation changed while the carrier was away")
