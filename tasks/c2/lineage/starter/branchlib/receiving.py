def held(ledger,channel):
    result={}
    for b in sorted(ledger.get(channel,[]),key=lambda b:(b["turn"],b["receipt"])):
        result.update(b["rows"])
    return result
