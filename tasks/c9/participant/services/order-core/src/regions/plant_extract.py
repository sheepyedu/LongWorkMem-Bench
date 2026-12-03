"""Freeze what a shift could know at a filing cutoff; never infer permission from a signature alone."""
from hashlib import sha256
import json
from platform_runtime.httpd import Conflict
from .attestation import packed
from .plant_book import checked_page,filing,identifier,query_scope,read_filing,search


def extract(store,data):
    key=identifier(data["extract"],"plant extract")
    cond,args,terms=query_scope(data)
    definition=packed({"known_at":args[0],"effective_by":args[1],"selection":terms}).decode()
    with store.write() as db:
        exists=db.execute("SELECT definition,summary FROM plant_extract WHERE name=?",(key,)).fetchone()
        if exists:
            if exists["definition"]!=definition:
                raise Conflict("different filing scope under an existing extract")
            return json.loads(exists["summary"])
        query=("SELECT ordinal,subject,digest,disposition,signer,ticket FROM plant_filing WHERE "
               +cond+" ORDER BY ordinal")
        entries=list(db.execute(query,args))
        subjects={}
        tickets={}
        for row in entries:
            subjects.setdefault(row["subject"],set()).add(row["disposition"])
            tickets.setdefault((row["signer"],row["ticket"]),set()).add(row["digest"])
        fields=[]
        for row in entries:
            fields.append({"filing":row["ordinal"],"digest":row["digest"],"ticket":row["ticket"],"office":row["signer"],
                           "contradictory_disposition":len(subjects[row["subject"]])>1,
                           "multiple_ticket_bodies":len(tickets[row["signer"],row["ticket"]])>1})
        summary={"extract":key,"scope":json.loads(definition),"records":len(fields),"content":sha256(packed(fields)).hexdigest(),
                 "disputed_subjects":sum(len(v)>1 for v in subjects.values()),
                 "ambiguous_tickets":sum(len(v)>1 for v in tickets.values())}
        summary["seal"]=sha256(packed(summary)).hexdigest()
        db.execute("INSERT INTO plant_extract VALUES(?,?,?)",(key,definition,packed(summary).decode()))
        db.executemany("INSERT INTO plant_extract_line VALUES(?,?,?)",
                       ((key,i,packed(v).decode()) for i,v in enumerate(fields,1)))
        return summary


def read(store,data):
    key=identifier(data["extract"],"plant extract")
    offset,limit=checked_page(data)
    db=store.connect()
    summary=db.execute("SELECT summary FROM plant_extract WHERE name=?",(key,)).fetchone()
    if not summary:raise ValueError("unknown plant extract")
    rows=db.execute("SELECT number,body FROM plant_extract_line WHERE name=? AND number>? ORDER BY number LIMIT ?",
                    (key,offset,limit+1)).fetchall()
    return {"summary":json.loads(summary[0]),"rows":[json.loads(row["body"]) for row in rows[:limit]],
            "next":rows[limit-1]["number"] if len(rows)>limit else None}


ROUTES={"/v1/plant-filing":filing,"/v1/plant-evidence":read_filing,"/v1/plant-search":search,
        "/v1/plant-extract":extract,"/v1/filed-plant-lines":read}
