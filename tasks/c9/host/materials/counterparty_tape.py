"""Correspondent producer for the pre-migration debit and correction interchange."""
from hashlib import sha256
import json


def issue(period, orders):
    serial = "CS-"+period
    lines = ["H|MC1|"+serial]
    cash = 0
    core = {"merchant_id","x_req_dedup_id","order_ref","merchant_sequence","ingress_ts",
            "market","currency","action","gross_minor","merchant_tier","commission_bps"}
    for order in orders:
        movement = {"confirm":"B","reverse":"A","cancel":"V"}[order["action"]]
        fee = f"{order['commission_bps']:05}" if "commission_bps" in order else " "*5
        lines.append(
            f"D{order['merchant_id']:<24}{order['x_req_dedup_id']:<32}{order['order_ref']:<32}"
            f"{order['merchant_sequence']:012}{order['ingress_ts']:012}{order['market']:<4}{order['currency']:3}"
            f"{movement}{order['gross_minor']:014}{order.get('merchant_tier',''):<12}{fee}"
        )
        extra = {k:v for k,v in order.items() if k not in core}
        if extra:
            lines.append("X|"+order["x_req_dedup_id"]+"|"+json.dumps(extra,sort_keys=True,separators=(",",":")))
        cash += {"confirm":1,"reverse":-1,"cancel":0}[order["action"]]*order["gross_minor"]
    digest = sha256(("\n".join(lines)+"\n").encode()).hexdigest()
    lines.append(f"T|{serial}|{len(orders)}|{cash}|{digest}")
    return {"layout":"merchant-cash-tape/1","contents":"\r\n".join(lines)+"\r\n"}
