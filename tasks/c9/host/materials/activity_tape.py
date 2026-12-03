"""Trading office's original flat account file, including separately counted continuation records."""
from urllib.parse import quote
from hashlib import sha256


def tape(data,aliases,sequence):
    stamp=data["through"].replace("-","")[2:]
    def record(code,*fields):
        return ",".join([code,*map(str,fields)])+"/"
    def key(v):
        return quote(v,safe="-._")
    bank="Continental"
    office="Settlement"
    file=[record("01",bank,office,stamp,"1830",sequence,"","","2")]
    group=[record("02",office,bank,"1",stamp,"1800","EUR","2")]
    debit=sum(row["amount"] for row in data["lines"] if row["amount"]>0)
    credit=-sum(row["amount"] for row in data["lines"] if row["amount"]<0)
    account=[
        record("03",key(data["route"]),"EUR","010",data["opening"],"","","015",data["closing"],"",""),
        record("88","100",credit,sum(r["amount"]<0 for r in data["lines"]),"",
                    "400",debit,sum(r["amount"]>0 for r in data["lines"]),"")
    ]
    for row in data["lines"]:
        code="698" if row["kind"]=="charge" else "195" if row["amount"]<0 else "495"
        refs=[aliases[k] for k in row["references"]]
        account.append(record("16",code,abs(row["amount"]),"Z",key(row["entry"]),
                              key(refs[0]) if refs else "","VAL="+row["value_date"].replace("-","")[2:]))
        if row["reverses"]:
            account.append(record("88","REV="+key(row["reverses"])))
        for ref in refs[1:]:
            account.append(record("88","REF="+key(ref)))
    control=data["opening"]+data["closing"]+2*(debit+credit)
    account.append(record("49",control,len(account)+1))
    group.extend(account)
    group.append(record("98",control,1,len(group)+1))
    file.extend(group)
    file.append(record("99",control,1,len(file)+1))
    return {"activity":"\r\n".join(file)+"\r\n","cover":[{"account":data["route"],"day":data["through"],"statement":data["number"]}],
            "previous":{data["number"]:data["previous"]}}


def import_original(line,data,aliases,sequence):
    payload=tape(data,aliases,sequence)
    receipt=line.request("ledger","bank-activity",payload)
    if line.request("ledger","bank-activity",payload)!=receipt:
        raise ValueError("retransmission of original bank activity changed its receipt")
    return receipt,{"activity_sha256":sha256(payload["activity"].encode("ascii")).hexdigest(),
                    "records":len(payload["activity"].splitlines()),"file":payload["activity"]}
