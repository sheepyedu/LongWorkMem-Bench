import json
import sys
from .codec import read,save
from .storage import database
from .project import Project
from .verdict import decide
from .notices import pending
from .outbox import emit

def main():
    verb,*a=sys.argv[1:]
    with database() as store:
        if verb=="load":
            for item in read(a[0]):store.put(item["kind"],item["doc"]["id"],item["doc"])
        elif verb=="decide":print(json.dumps(decide(store,read(a[0]))))
        elif verb=="receipt":
            rec=store.get("decision",a[0]+"/"+a[1]);print(json.dumps(rec["receipt"] if rec else None))
        else:
            p=Project(store)
            if verb=="history":
                save(a[1],[p.row(q["head"],q["series"],q["rid"]) for q in read(a[0])]);return
            rows=[p.row(a[0],q["series"],q["rid"]) for q in read(a[1])]
            if verb=="view":save(a[2],rows)
            elif verb=="emit":emit(a[3],a[0],pending(a[0],rows,read(a[2])))
            else:raise ValueError(verb)
