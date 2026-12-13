from collections import Counter
from .movements import owner_state,scan
from .scope import Boundary,File,ordinal,signature


class Trail:
    def __init__(self):
        self.original=None
        self.last=None
        self.changes=[]
        self.gross=0
        self.fees=0
        self.posted=0
        self.currencies=Counter()
        self.positions=set()
        self.highest=0
        self.out_of_order=[]
        self.repeated_positions=[]
        self.proofs=[]

    def add(self,event):
        if self.original is None:self.original=event
        if self.last is None or event.outcome!=self.last.outcome:
            self.changes.append({"receipt":event.accepted,"from":self.last.outcome if self.last else None,
                                 "to":event.outcome,"trace":event.trace})
        if event.merchant_position in self.positions:
            self.repeated_positions.append(event.accepted)
        if event.merchant_position<self.highest:self.out_of_order.append(event.accepted)
        self.positions.add(event.merchant_position)
        self.highest=max(self.highest,event.merchant_position)
        if event.transfer is not None:
            gross,fees=event.economic_amount()
            self.gross+=gross;self.fees+=fees;self.posted+=1
        self.currencies[event.currency]+=1
        self.proofs.append(signature(event.summary()))
        self.last=event

    def export(self):
        return {"found":self.original is not None,"phase":self.last.outcome if self.last else None,
                "first_receipt":self.original.accepted if self.original else None,
                "last_receipt":self.last.accepted if self.last else None,
                "requests":len(self.proofs),"postings":self.posted,"gross_atoms":self.gross,"fee_atoms":self.fees,
                "net_atoms":self.gross-self.fees,"currencies":dict(self.currencies),
                "state_changes":self.changes,"late_positions":self.out_of_order,
                "repeated_positions":self.repeated_positions,"history_digest":signature(self.proofs)}


def collect(db,case,cut):
    trail=Trail()
    for event in scan(db,case,cut):trail.add(event)
    return trail.export()


def status(store,request):
    db=store.connect()
    case=File.read(request)
    # Pin intake, outbox, and current booking row to a single read snapshot.
    db.execute("BEGIN")
    try:
        cut=Boundary.read(db,request)
        report=collect(db,case,cut)
        return {"merchant":case.merchant,"booking":case.booking,"boundary":cut.export(),
                "as_known":report,"current_owner_state":owner_state(db,case)}
    finally:db.rollback()


def page(store,request):
    db=store.connect()
    case=File.read(request)
    after=ordinal(request.get("after",0),"case cursor")
    limit=ordinal(request.get("limit",64),"page size")
    if not 1<=limit<=512:raise ValueError("invalid case history page size")
    db.execute("BEGIN")
    try:
        cut=Boundary.read(db,request)
        if after>cut.receipt:raise ValueError("page starts beyond the selected receipt boundary")
        out=[];more=False
        for event in scan(db,case,cut,after):
            if len(out)==limit:
                more=True;break
            out.append(event.summary())
        return {"boundary":cut.export(),"events":out,"next":out[-1]["receipt"] if more else None}
    finally:db.rollback()


def credit_file(store, request):
    """Return credit matches as they could be known at one booking-office close."""
    from .movements import CreditFile
    case = File.read(request)
    limit = ordinal(request.get("limit", 64), "credit page size")
    if not 1 <= limit <= 256:
        raise ValueError("credit file page must have between one and 256 rows")
    db = store.connect()
    db.execute("BEGIN")
    try:
        cursor = request.get("cursor")
        criteria = dict(request)
        if cursor is not None:
            if type(cursor) is not dict or not {"scope","through_receipt","after"} <= cursor.keys():
                raise ValueError("incomplete credit file cursor")
            for field in ("through_receipt", "committed_through", "received_through"):
                if field not in cursor:
                    continue
                if field in criteria and criteria[field] != cursor[field]:
                    raise ValueError("credit file boundary changed")
                criteria[field] = cursor[field]
        cut = Boundary.read(db, criteria)
        scope = signature([case.merchant, case.booking, cut.export()])
        offset = 0
        if cursor is not None:
            if cursor["scope"] != scope:
                raise ValueError("cursor belongs to a different customer file or time window")
            offset = ordinal(cursor["after"], "credit file offset")
        register = CreditFile()
        for event in scan(db, case, cut):
            register.accept(event)
        if offset > len(register.allocations):
            raise ValueError("credit file offset exceeds the filed matches")
        page = register.allocations[offset:offset + limit]
        next_offset = offset + len(page)
        following = ({"scope": scope, **cut.export(), "after": next_offset}
                     if next_offset < len(register.allocations) else None)
        return {"merchant": case.merchant, "booking": case.booking, "boundary": cut.export(),
                "balances": register.balances(), "rows": page, "next": following}
    finally:
        db.rollback()
