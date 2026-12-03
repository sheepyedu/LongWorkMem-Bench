"""Opening reconciliation checks. Expected values are independent of the six services."""
from .flow import journal_rows,Line, admission
from .oracle import settle
from .receipts import Observation as O
from .protocol import CandidateFailure


def f01(cluster):
    line=Line(cluster)
    book=admission("Hazel",1,ingress_ts=2591999)
    reverse=admission("Hazel",2,action="reverse",gross_minor=5000,ingress_ts=2592001,order_ref="book-1")
    correct=settle(book).merchant
    try:
        line.deliver(book,book["ingress_ts"])
        before=line.statement("Hazel",29,30)
        ordinary=O("ordinary-day","1",before["net"],correct)
    except CandidateFailure as exc:
        ordinary=O("ordinary-day","1",{"application_error":str(exc)},"positive sales")
    try:
        line.deliver(reverse,reverse["ingress_ts"])
        after=line.statement("Hazel",29,31)
        balance=line.balance("Hazel",29*86400,31*86400)
        goal=correct+settle(reverse).merchant
        adjusted=O("cross-month","2",[after["net"],-balance.get("merchant",0)],[goal,goal])
    except CandidateFailure as exc:
        adjusted=O("cross-month","2",{"application_error":str(exc)},"carried partial correction")
    merchant="Cedar Quay"
    payments=[admission(merchant,i,ingress_ts=2600000+i,gross_minor=value,
                        x_req_dedup_id=f"cedar-sale-{i}",order_ref=f"cedar-daily-{i}")
              for i,value in enumerate((3750,820,11333),start=1)]
    try:
        for payment in payments:
            line.deliver(payment,payment["ingress_ts"])
        summary=line.statement(merchant,30,31)
        accumulated=O("incremental-sales","1",[summary["movements"],summary["net"]],
                      [len(payments),sum(settle(p).merchant for p in payments)])
    except CandidateFailure as exc:
        accumulated=O("incremental-sales","1",{"application_error":str(exc)},"all three positive sales")
    return [adjusted,ordinary,accumulated]


def f02(cluster):
    line=Line(cluster)
    out=[]
    for name,options in [("explicit-zero",{"commission_bps":0}),("missing",{})]:
        order=admission(name,1,**options)
        try:
            ref=line.deliver(order,order["ingress_ts"])
            balance=line.balance(name)
            entries=list(journal_rows(line,256))
            posted=[(r["gross_atoms"],r["fee_atoms"]) for r in entries if r["journal_ref"]==ref]
            truth=settle(order)
            out.append(O(name,"2",[balance.get("clearing"),-balance.get("commission",0),-balance.get("merchant",0),posted],
                         [truth.cleared,truth.fee,truth.merchant,[(truth.cleared,truth.fee)]]))
        except CandidateFailure as exc:
            out.append(O(name,"2",{"application_error":str(exc)},"one correctly priced booked order"))
    return out


def foreign_exchange_book():
    # One correspondent closes 1,000 small FX bills. Credits refer to a real
    # earlier purchase on the same rate and never exceed its original principal.
    orders=[]
    rates=(65,84,None,125,175,250,None,375)
    for n in range(1,1001):
        fee=rates[(n//3)%len(rates)]
        terms={"currency":"USD","merchant_tier":"enterprise" if n%5==0 else "retail"}
        if fee is not None:terms["commission_bps"]=fee
        quantity=1+(n*97+n//11*29)%1801
        if n%6==0:
            source=orders[-1]
            terms.update(action="reverse",order_ref=source["order_ref"],merchant_tier=source["merchant_tier"])
            if "commission_bps" in source:terms["commission_bps"]=source["commission_bps"]
            else:terms.pop("commission_bps",None)
            quantity=source["gross_minor"] if n%12==0 else max(1,source["gross_minor"]//2)
        orders.append(admission("Mistral",n,gross_minor=quantity,**terms))
    return orders


def finish_cash_book(expected_count, advance, read_book, *, initial_count=0):
    """The client's requested page size is an upper bound. Progress comes from the book."""
    from math import ceil
    count = initial_count
    # Start with the number of full pages. Afterwards allow a shorter service page.
    turns = ceil((expected_count - count) / 100)
    stalled = 0
    while True:
        attempted = 0
        for _ in range(turns):
            attempted += 1
            try:
                advance()
            except CandidateFailure:
                # A lost acknowledgement can follow a committed posting or bank signature.
                break
        book = read_book()
        new_count = len(book)
        if new_count >= expected_count or new_count < count:
            return book
        if new_count == count:
            stalled += 1
            if stalled >= 2:
                return book
            turns = 1
        else:
            stalled = 0
            remaining = expected_count - new_count
            turns = min(32, ceil(remaining * attempted / (new_count - count)))
        count = new_count


def f03(cluster):
    line=Line(cluster)
    # Keep one merchant so the partner's day-end balance includes residual allocation.
    batch=foreign_exchange_book()
    keys=line.request("gateway","orders",{"now":52000,"orders":batch})["receipts"]
    if len(keys)!=len(batch) or len(set(keys))!=len(keys):raise CandidateFailure("distinct cash admissions required")
    truth=[settle(o) for o in batch]
    wanted=[sum(v.cleared for v in truth),-sum(v.fee for v in truth),-sum(v.merchant for v in truth)]
    expected=[(key,v.cleared,v.fee) for key,v in zip(keys,truth,strict=True)]
    complete_journal=False
    def pump():
        return line.request("orders","pump",{"now":52000,"limit":100})
    try:
        movements=finish_cash_book(
            len(batch),pump,lambda:list(journal_rows(line,len(batch))))
        complete_journal=len(movements)==len(batch)
        accounts=line.balance("Mistral")
        posted=[accounts.get(key,0) for key in ("clearing","commission","merchant")]
        evidence=[(row["journal_ref"],row["gross_atoms"],row["fee_atoms"]) for row in movements]
        cash_book=O("subcent-double-entry","2",[posted,len(evidence),sorted(evidence)==sorted(expected)],
                    [wanted,len(batch),True])
    except CandidateFailure as exc:
        cash_book=O("subcent-double-entry","2",{"application_error":str(exc)},"a complete and balanced cash book")
    def present():
        if not complete_journal:
            try:pump()
            except CandidateFailure:pass
        return line.request("ledger","publish",{"limit":100})
    vouchers=finish_cash_book(len(batch),present,cluster.partner_records)
    correct=len(vouchers)==len(truth) and all(
        row["sequence"]==idx and row["customer"]=="Mistral" and row["receipt_key"]==keys[idx-1] and {k:row[k] for k in ("principal","commission","proceeds")}==v.remittance()
        for idx,(row,v) in enumerate(zip(vouchers,truth),1))
    return [cash_book,O("partner-day-close","2",correct,True)]
