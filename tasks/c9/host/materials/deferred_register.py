"""Reconstruct the separate office copies of a promotion rehearsal on the preceding release."""
from collections import Counter
from ..cluster import Cluster
from ..flow import Line, admission


def capture(image):
    merchants=("EU-Tenant-1","EU-Tenant-2","West Harbour","Cedar Sales")
    counts=Counter()
    requests=[]
    postings=[]
    lane_changes=[]
    prices=[]
    statements=[]
    short={}
    def folio(key):
        # Truncated identifiers are used only for hand matching on the paper copy.
        alias=key[:10]
        if short.setdefault(alias,key)!=key:
            raise ValueError("duplicate abbreviated folio in the rehearsal book")
        return alias
    cutoff=172800
    with Cluster({role:image for role in Cluster.names}) as fleet:
        line=Line(fleet)
        def window(t):
            entries=line.request("dispatcher","offsets",{"partition":"booking.lifecycle","now":t,"limit":512})["items"]
            return {r["trace_ref"]:r for r in entries}
        for wave,(received,worked) in enumerate(((cutoff-900,cutoff-400),(cutoff-125,cutoff+36*3600),
                                                  (cutoff+200,cutoff+36*3600+300))):
            orders=[]
            for i in range(32):
                merchant=merchants[i%len(merchants)]
                counts[merchant]+=1
                seq=counts[merchant]
                memo=f"WP-{wave*32+i+301}"
                e=admission(merchant,seq,market=("AP","EU")[(i//4)%2],currency=("EUR","USD")[(i//2)%2],
                            ingress_ts=received+i,gross_minor=10401+(i*903+wave*1301)%28199,
                            merchant_tier=("retail","enterprise")[(i//3)%2],
                            order_ref=memo,x_req_dedup_id=f"shift/{merchant}/{seq}")
                if i%7==0:e["commission_bps"]=0
                elif i%11==0:e["commission_bps"]=84
                if seq%6==0:
                    e.update(order_ref=f"WP-{wave*32+i+297}",action="reverse",gross_minor=e["gross_minor"]//3)
                orders.append(e)
            refs=line.request("gateway","orders",{"orders":orders,"now":received+31})["receipts"]
            before=window(received+31)
            line.request("orders","pump",{"now":worked,"limit":len(orders)})
            line.request("ledger","publish",{"limit":len(orders)})
            after=window(worked)
            for e,key in zip(orders,refs,strict=True):
                f=folio(key)
                requests.append([e["merchant_id"],e["merchant_sequence"],f,e["order_ref"],e["action"],
                                 e["ingress_ts"],e["market"],e["currency"],e["merchant_tier"],e["gross_minor"],e.get("commission_bps","blank")])
                source=before[key];closed=after[key]
                if source["state"]!="available" or closed["state"]!="closed":
                    raise ValueError("wave failed to move from intake to an acknowledged carrier handoff")
                lane_changes.append([source["position"],f,source["lane"],source["next_eligible"],
                                     source["state"],closed["state"],closed["lease"]])
            for band in ("retail","enterprise"):
                for currency in ("EUR","USD"):
                    for at in (received,worked):
                        r=line.request("price","rate",{"band":band,"currency":currency,"at":at})
                        prices.append([at,band,currency,r["authority"],r["valid_from"],r["rate_bps"],r["fx_num"],r["fx_den"]])
        booked=line.request("ledger","changes",{"after":0,"limit":512})["entries"]
        bank=fleet.partner_records()
        for r in booked:
            postings.append([r["position"],folio(r["journal_ref"]),r["cohort"],r["booking_ref"],r["effective_at"],
                             r["posted_at"],r["authority"],r["gross_atoms"],r["fee_atoms"]])
        bank_rows=[[r["customer"],r["sequence"],folio(r["receipt_key"]),r["origin"],r["format"],r["principal"],
                   r["commission"],r["proceeds"]] for r in bank]
        if len(requests)!=96 or set(short.values())!={r["journal_ref"] for r in booked} or len(bank)!=96:
            raise ValueError("issuing and receiving offices disagree on the rehearsal population")
        if len(booked)!=96 or {r["receipt_key"] for r in bank}!=set(short.values()):
            raise ValueError("bank and clearing registers contain different transactions")
        for customer in merchants:
            for first,last in ((1,2),(2,3),(1,3),(3,5)):
                r=line.statement(customer,first,last)
                statements.append([customer,first,last,r["movements"],r["gross"],r["fee"],r["net"]])
    return [
        ("Merchant counterfoils",["Merchant","Sequence","Folio","Ticket","Movement","Received","Area","Currency","Band","Minor units","Election"],requests),
        ("Carrier change register",["Ordinal","Folio","Lane","Available from","Intake","At handback","Lease"],lane_changes),
        ("Dealing-room sheets",["As of","Band","Currency","Authority","In force from","Basis points","FX numerator","FX denominator"],prices),
        ("Clearing journal",["Position","Folio","Account","Ticket","Effective","Posted","Authority","Gross atoms","Charge atoms"],postings),
        ("Correspondent acknowledgements",["Customer","Sequence","Folio","Origin","Edition","Principal cents","Commission cents","Proceeds cents"],bank_rows),
        ("Period statements",["Customer","First day","Until (exclusive)","Movements","Gross atoms","Fee atoms","Net atoms"],statements),
    ]


def attach(folder, packet):
    if len(packet)!=6:
        raise ValueError("the rehearsal requires an independent copy from each office")
    for index,(title,columns,rows) in enumerate(packet,41):
        path=folder/f"handoff-{index:03}.md"
        if not path.is_file() or not rows:
            raise ValueError("missing overnight handoff or original register")
        with path.open("a") as f:
            f.write("\n## "+title+"\n\n")
            f.write("Filed with the overnight desk after the three intake waves. The folio shorthand is common to the paper registers.\n\n")
            f.write("| "+" | ".join(columns)+" |\n"+"|"+"---|"*len(columns)+"\n")
            for row in rows:
                f.write("| "+" | ".join(map(str,row))+" |\n")
