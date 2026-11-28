import json
from collections import UserDict
from functools import partial
from pathlib import Path

import calendar_io
import ledger
import relay
from clearing_store import owner,orders


class Owners(UserDict):
    def __init__(self, db, known):
        super().__init__()
        self.get_at=partial(owner,db,known=known)

    def for_item(self, order, case):
        address=order["address"]
        if address not in self.data:
            self[address]=self.get_at(address,case["accepted_at"])
        return self[address]


def records(db,cases,direct,known):
    idx=orders(db,known)
    aliases=Owners(db,known)
    for case in cases:
        order=idx[case["case"]]
        who=aliases.for_item(order,case)
        delivered=ledger.held(direct,order["channel"],known).get(order["uid"],{})
        credit=who==order["booking"]
        already=delivered.get("utc")==order["due"]
        row=dict(case=case["case"],asof=known,owner=who,due=order["due"],carrier_credit=credit,
                 action="settled" if credit or already else "retry")
        yield row,order


def dispatch(rows,dest):
    dest.mkdir(exist_ok=True,parents=True)
    manifest=[]
    for view,o in rows:
        if view["action"]=="settled":continue
        file=dest/(o["channel"]+".ics")
        file.write_text(calendar_io.encode([dict(uid=o["uid"],utc=o["due"],status="CONFIRMED")]))
        manifest.append(dict(channel=o["channel"],key=o["key"],file=str(file)))
    (dest/"dispatch.json").write_text(json.dumps(manifest))
