import json
from bankbook.identifiers import expand
from bankbook.statement import Statement, book
from correspondence.advice import digest, packed
from platform_runtime.httpd import Conflict


def post_message(store,request,message,namespace,version,raw):
    if not raw:raise ValueError("no statements in bank message")
    if len({s["number"] for s in raw})!=len(raw):raise ValueError("statement repeated in one message")
    prior=request.get("previous",{})
    if not isinstance(prior,dict) or set(prior)-{s["number"] for s in raw}:
        raise ValueError("preceding-statement map contains an unknown statement number")
    # Freeze the semantic intake before translating a bank identifier against the
    # current directory. A retry after a later mandate change returns the original receipt.
    for s in raw:s["previous"]=prior.get(s["number"])
    fingerprint=digest([namespace,raw])
    with store.write() as db:
        existing=db.execute("SELECT intake_digest,response FROM bank_message WHERE message_id=?",(message,)).fetchone()
        if existing:
            if fingerprint!=existing["intake_digest"]:raise Conflict("bank message changed after acceptance")
            return json.loads(existing["response"])
        accepted=[]
        for source in raw:
            accepted.append(book(db,Statement.read(resolve_aliases(db,source))))
        response={"message":message,"format":version,"statements":accepted}
        db.execute("INSERT INTO bank_message VALUES(?,?,?,?)",(message,namespace,fingerprint,packed(response)))
        return response


def resolve_aliases(db, source):
    rows=[]
    for row in source["lines"]:
        references=[expand(db,source["route"],source["currency"],ref) for ref in row["references"]]
        translated={**row,"references":references}
        if "transfer_amounts" in row:
            if len(set(references))!=len(references):
                raise ValueError("two transaction identifiers resolve to one remittance")
            translated["transfer_amounts"]={resolved:row["transfer_amounts"][raw]
                                            for raw,resolved in zip(row["references"],references,strict=True)}
        rows.append(translated)
    return {**source,"lines":rows}
