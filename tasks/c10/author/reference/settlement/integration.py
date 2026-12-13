"""Customer contracts shared by the gateway and its downstream services."""

def proposal(r):
    # Only a proposed route; a separate host service independently authorizes it.
    if r["issuer"]!=r["tenant"]:return {"allowed":False,"region":None}
    if r["action"]=="report":return {"allowed":True,"region":r["home"]}
    if r["action"]=="cache" and not r["pilot"]:return {"allowed":False,"region":None}
    movable=(r["action"]!="retry" or r["timed_out"]) and (
        not r["protected"] or all(t is not None and t<=r["at"] for t in (r["ops_signed"],r["compliance_signed"])))
    return {"allowed":True,"region":r["destination"] if movable else r["home"]}


def replay_identity(r):
    return r["reference"]


def export_basis(receipt):
    return receipt["commission"]


def accounting_amount(amount):
    return amount


def needs_audit(gross, intake):
    return abs(gross)>=1000000


def choose_rate(requested, effective):
    return effective if requested is None else requested


def partition(r):
    # Partition keys remain consumable by the originally installed v1 fleet.
    return r["merchant"]


def carry_extensions(r):
    return r.get("extensions",{})


def callback_order(records):
    return sorted(records,key=lambda x:x["payload"]["sequence"])
