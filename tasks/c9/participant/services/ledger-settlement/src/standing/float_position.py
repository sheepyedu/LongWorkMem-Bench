from correspondence.advice import integer, label


def positions(store, request):
    pool=label(request["pool"],"pool");after=request.get("after","")
    if not isinstance(after,str):raise ValueError("invalid position cursor")
    size=integer(request.get("limit",128),"page size",1,512)
    records=store.connect().execute("""
        SELECT a.ticket,a.units,a.merchant,a.closed,w.series,w.revision,w.due,w.operation
        FROM allocations a LEFT JOIN standing_warrant w ON a.ticket=w.ticket WHERE a.pool=? AND a.ticket>?
        ORDER BY a.ticket LIMIT ?""",(pool,after,size+1)).fetchall()
    return {"pool":pool,"items":[dict(row) for row in records[:size]],
            "next":records[size-1]["ticket"] if len(records)>size else None}


def treaty_history(store,request):
    import json
    series=label(request["series"],"series")
    after=integer(request.get("after",0),"revision cursor",0,65535)
    size=integer(request.get("limit",16),"page size",1,256)
    rows=store.connect().execute("SELECT revision,body,fingerprint FROM standing_terms WHERE series=? AND revision>? "
                                "ORDER BY revision LIMIT ?",(series,after,size+1)).fetchall()
    items=[{"terms":json.loads(row["body"]),"fingerprint":row["fingerprint"]} for row in rows[:size]]
    return {"series":series,"revisions":items,"next":rows[size-1]["revision"] if len(rows)>size else None}


class FloatAccount:
    """Reconstruct customer claims separately from the custodian's retained balances."""

    def __init__(self, basis, carried):
        self.funded = basis["funded"]
        self.reserved = basis["reserved"]
        self.available = basis["available"]
        self.claims = {}
        self.claim_total = 0
        self.customer = {}
        for row in carried:
            self._book(row["ticket"], row["merchant"], row["units"])
        self.teller = (self.available, self.reserved)

    def _book(self, ticket, merchant, delta):
        position = self.claims.get(ticket, 0) + delta
        if position < 0:
            raise ValueError("collection exceeded the open warrant")
        if position:
            self.claims[ticket] = position
        else:
            self.claims.pop(ticket, None)
        net = self.customer.get(merchant, 0) + delta
        if net:
            self.customer[merchant] = net
        else:
            self.customer.pop(merchant, None)
        self.claim_total += delta

    def enter(self, row):
        units = row["units"]
        if row["form"] == "fund":
            self.funded += units
            self.available += units
        else:
            increase = units if row["form"] == "draw" else -units
            self._book(row["ticket"], row["merchant"], increase)
            self.reserved += increase
            self.available -= increase
        self.teller = (row["cash_balance"], row["held_balance"])

    def balance(self):
        cash, held = self.teller
        return {"funded": self.funded, "available": self.available, "reserved": self.reserved,
                "claims": self.claim_total, "tickets": len(self.claims),
                "cashier_available": cash, "cashier_reserved": held}

    def differences(self):
        cash, held = self.teller
        return {"funding": self.funded - cash - held,
                "unallocated": cash - self.available, "earmarked": held - self.claim_total,
                "overdrawn": max(-self.available, 0)}
