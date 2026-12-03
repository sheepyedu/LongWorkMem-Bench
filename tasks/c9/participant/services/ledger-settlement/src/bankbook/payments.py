"""Release merchant cash instructions from a closed, reconciled external voucher file."""
from collections import defaultdict
import json
from correspondence.advice import digest, label, packed
from correspondence.register import header, read_pages
from platform_runtime.httpd import Conflict
from . import identifiers
from .calendar import day
from .mandate import resolve


def issue(store, request):
    document = label(request["document"], "voucher file")
    cutoff = day(request["cutoff"]).isoformat()
    with store.write() as db:
        previous = db.execute("SELECT cutoff,receipt FROM bank_release WHERE document=?", (document,)).fetchone()
        if previous:
            if previous["cutoff"] != cutoff:
                raise Conflict("file was already released under another value date")
            return json.loads(previous["receipt"])
        state = header(db, document)
        if state["result"] is None or not json.loads(state["result"])["balanced"]:
            raise Conflict("release requires a reconciled correspondent file")
        groups = defaultdict(list)
        for _, row in read_pages(db, document):
            groups[row["customer"],row["origin"],row["format"]].append(row)
        instructions = []
        for (owner,market,edition), lines in sorted(groups.items()):
            contract = resolve(db, owner, market, cutoff)
            if contract.currency!="EUR":
                raise Conflict("bank mandate is not denominated in the EUR clearing book")
            members = sorted((line["receipt_key"],line["sequence"],line["proceeds"]) for line in lines)
            for voucher,_,_ in members:
                if db.execute("SELECT 1 FROM bank_member WHERE voucher=?", (voucher,)).fetchone():
                    raise Conflict("voucher already belongs to an issued cash file")
            key = digest([document,owner,market,edition,contract.authority,members])
            instruction = {
                "reference": key, "bank_reference": identifiers.short_reference(key), "document": document, "owner": owner, "market": market,
                "edition": edition, "route": contract.route, "currency": contract.currency,
                "amount": sum(m[2] for m in members), "count": len(members),
                "authority": contract.authority, "due": contract.due(cutoff),
            }
            db.execute("INSERT INTO bank_payment(reference,document,route,currency,due,amount,body) "
                       "VALUES(?,?,?,?,?,?,?)",
                       (key,document,contract.route,contract.currency,instruction["due"],
                        instruction["amount"],packed(instruction)))
            identifiers.register(db,contract.route,contract.currency,key)
            db.executemany("INSERT INTO bank_member VALUES(?,?,?)",[(key,m[0],m[2]) for m in members])
            instructions.append(instruction)
        answer = {"document":document, "cutoff":cutoff, "instructions":instructions,
                  "release_id":digest([document,cutoff,[i["reference"] for i in instructions]])}
        db.execute("INSERT INTO bank_release VALUES(?,?,?)",(document,cutoff,packed(answer)))
        return answer


def detail(store, request):
    key=label(request["reference"],"payment reference")
    db=store.connect()
    row=db.execute("SELECT body FROM bank_payment WHERE reference=?",(key,)).fetchone()
    if row is None:raise ValueError("unknown payment reference")
    entries=db.execute("SELECT voucher,amount FROM bank_member WHERE reference=? ORDER BY voucher",(key,))
    return {"instruction":json.loads(row["body"]),"vouchers":[dict(r) for r in entries]}


def outbound_file(store, request):
    """File the positive credit transfers in one previously reconciled release and route."""
    message=label(request["message"],"original bank message")
    if len(message)>35:
        raise ValueError("outbound message identifier exceeds the bank field")
    doc=label(request["document"],"reconciled voucher document")
    route=label(request["route"],"correspondent route")
    with store.write() as db:
        known=db.execute("SELECT document,route,body FROM outbound_file WHERE message=?",(message,)).fetchone()
        if known:
            if (known["document"],known["route"])!=(doc,route):
                raise Conflict("outbound file number is already assigned")
            return json.loads(known["body"])
        prior=db.execute("SELECT message FROM outbound_file WHERE document=? AND route=?",(doc,route)).fetchone()
        if prior:
            raise Conflict("the same transfer batch was already issued in "+prior["message"])
        release=db.execute("SELECT receipt FROM bank_release WHERE document=?",(doc,)).fetchone()
        if not release:
            raise ValueError("no executed bank release for this document")
        original=json.loads(release["receipt"])
        # A debit collection and a zero remittance never become outbound credit transfers.
        eligible=[item for item in original["instructions"] if item["route"]==route and item["amount"]>0]
        if not eligible:
            raise ValueError("no outward credit transfers for this route")
        currencies={item["currency"] for item in eligible}
        if len(currencies)!=1:
            raise ValueError("the bank cover requires a single control-sum currency")
        batches=defaultdict(list)
        for entry in eligible:
            batch="PB-"+digest([message,entry["due"],entry["market"]])[:28]
            batches[batch].append({"end_to_end":entry["bank_reference"],"reference":entry["reference"],
                                  "amount":entry["amount"],"due":entry["due"],"owner":entry["owner"]})
        payments=[{"batch":batch,"transfers":sorted(rows,key=lambda t:t["end_to_end"]),
                   "count":len(rows),"sum":sum(t["amount"] for t in rows)} for batch,rows in sorted(batches.items())]
        cover={"message":message,"document":doc,"release_seal":original["release_id"],"route":route,
               "currency":currencies.pop(),"count":len(eligible),"sum":sum(row["sum"] for row in payments),"batches":payments}
        receipt={**cover,"seal":digest(cover)}
        db.execute("INSERT INTO outbound_file VALUES(?,?,?,?)",(message,doc,route,packed(receipt)))
        return receipt
