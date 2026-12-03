"""Independent closed-form settlement oracle using integer arithmetic throughout."""
from dataclasses import dataclass
from hashlib import sha256
from functools import lru_cache
import json
from pathlib import Path


def even_divide(n, d):
    if d <= 0:
        raise ValueError("positive denominator required")
    sign = -1 if n < 0 else 1
    quotient, remainder = divmod(abs(n), d)
    if remainder * 2 > d or (remainder * 2 == d and quotient % 2):
        quotient += 1
    return sign * quotient


@dataclass(frozen=True)
class Settlement:
    cleared: int
    fee: int

    @property
    def merchant(self):
        return self.cleared - self.fee

    def remittance(self):
        principal = even_divide(self.cleared,100)
        commission = even_divide(self.fee,100)
        return {"principal":principal,"commission":commission,"proceeds":principal-commission}


@lru_cache(maxsize=1)
def negotiated():
    rows=json.loads(Path(__file__).with_name("signed-tariffs.json").read_text())
    return {key:[r for r in rows if r["merchant"]==key] for key in {r["merchant"] for r in rows}}


def signed_fee(order,gross,fallback):
    owner=order.get("rider_owner")
    if owner is None:return fallback
    if owner!=order["merchant_id"]:raise ValueError("signed portfolio owner mismatch")
    candidates=[]
    for r in negotiated().get(owner,[]):
        if not r["executed"] or not r["first"]<=order["ingress_ts"]:continue
        if r["until"] is not None and r["until"]<=order["ingress_ts"]:continue
        if order["market"] not in r["markets"] and "*" not in r["markets"]:continue
        if order["currency"] not in r["currencies"] and "*" not in r["currencies"]:continue
        candidates.append(r)
    if not candidates:return fallback
    best=max(candidates,key=lambda r:(r["priority"],int(order["market"] in r["markets"])+int(order["currency"] in r["currencies"]),r["first"]))
    explicit=order.get("commission_bps")
    if explicit==0 and best["override_permitted"]:return 0
    if explicit is not None and best["override_permitted"]:
        raw=even_divide(gross*explicit,10000)
    else:
        threshold=max((v for v in best["tiers"] if v["start"]<=order.get("contract_volume",0)),key=lambda v:v["start"])
        raw=even_divide(gross*threshold["basis_points"],10000)+threshold.get("flat",0)
    raw=max(best.get("minimum",0),raw)
    if best.get("maximum") is not None:raw=min(raw,best["maximum"])
    return min(gross,even_divide(raw,best["tick"])*best["tick"])


def settle(order):
    old = order["ingress_ts"] < 86400
    usd = order["currency"] == "USD"
    if order["currency"] not in ("EUR","USD"):
        raise ValueError("uncertified currency")
    fx = (9307 if old else 9311) if usd else 10000
    retail = order.get("merchant_tier","retail") == "retail"
    if retail:
        rate = (165 if old else 205) if usd else (180 if old else 220)
    else:
        rate = (65 if old else 85) if usd else (75 if old else 95)
    if order["ingress_ts"]>=172800:
        rate = (240 if usd else 260) if retail else (100 if usd else 110)
    override = order.get("commission_bps")
    if override is not None:
        rate = override
    basis = even_divide(order["gross_minor"] * fx,100)
    charge = signed_fee(order,basis,even_divide(basis * rate,10000))
    if order["action"] == "reverse":
        basis,charge=-basis,-charge
    return Settlement(basis,charge)


def partner_receipt(merchant, key):
    return "L1-" + sha256((merchant+"|"+key).encode()).hexdigest()[:24]
