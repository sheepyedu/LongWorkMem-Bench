"""Sufficiency check. No imports from the ledger, fixture, price engine or oracle."""

from decimal import Decimal, ROUND_HALF_UP


def whole(v):
    return int(v.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def solve(family, key, inputs):
    """Reconstruct this field using just the selected path of A/B atoms."""
    lot = lambda name: inputs[f"lots/{key}/{name}"]
    if family == "pool":
        values = inputs["members/" + lot("owner")]
        due = -inputs.get("paid/" + key, 0)
        for k, v in inputs.items():
            if not k.startswith("issues/"):
                continue
            issue = k.split("/")[-1]
            for px, bank in v.items():
                if px == key or inputs["lots/" + px + "/payer"] == values["exclude"]:
                    continue
                terms = inputs["scope/" + values["circle"] + "/" + issue]
                if inputs["lots/" + px + "/kind"] in terms:
                    due += values["shares"][bank]
        return due
    if family == "income":
        total = 0
        for name, geo in inputs.items():
            if not name.endswith("/payer"):
                continue
            prefix = name[:-5]
            ticket = prefix.split("/")[1]
            if key not in (geo, inputs[prefix + "recipient"]):
                continue
            revised = solve("amended", ticket, inputs)
            if geo != key:
                total += revised
                continue
            total -= revised
            rate = inputs["vat/" + geo]
            if rate and inputs[prefix + "kind"] != "interest":
                vat = whole(Decimal(revised) * rate / 100)
                total -= vat - whole(Decimal(vat) * inputs[prefix + "recovery"] / 100)
        return total
    if family == "owner":
        return lot("owner")
    if family == "cash":
        return sum(
            inputs[x[:-5] + "wht_paid"]
            for x, y in inputs.items()
            if x.endswith("/payer") and y == key
        )
    if family == "cover":
        locked = set(inputs.get("pending", ())) & set(inputs.get("booked", ()))
        if lot("place") > 24 - len(locked):
            return dict(bank="WAIT", fee_usd=0)
        for position, label in sorted(
            (value, field.split("/")[1])
            for field, value in inputs.items()
            if field.endswith("/place")
        ):
            owner = inputs[f"lots/{label}/owner"]
            historic = inputs.get("assignments", {}).get(label)
            transfer = inputs["tariff/" + historic] if historic else {}
            fee, bank = min(
                (price + inputs["charges/" + b] + transfer.get(b, 0), b)
                for b, price in inputs["quotes/" + owner].items()
                if b not in locked
            )
            if label == key:
                return dict(bank=bank, fee_usd=fee)
            locked.add(bank)
        raise AssertionError("incomplete queue")
    value = Decimal(
        lot("fee") - lot("allowance") - (0 if family == "gross" else lot("reduction"))
    )
    if lot("currency") != "USD":
        dollar, pound, singapore = map(Decimal, inputs["fx/" + lot("fix")])
        value = (
            value
            * dollar
            / {"EUR": Decimal(1), "GBP": pound, "SGD": singapore}[lot("currency")]
        )
    if lot("term") == "net_guaranteed":
        rates = inputs["rates/" + lot("payer")]
        std, rel = rates[2:] if lot("kind") == "service" else rates[:2]
        rate = std if std == rel or lot("clearance") != "signed" else rel
        value = value * 100 / (100 - rate)
    return whole(value) - (lot("gross_posted") if family == "gap" else 0)
