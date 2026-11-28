import json
import os
import sys
from feedkit import checkpoint, store, wire
from feedkit.projector import Projector


def main(args):
    verb,*rest=args
    site=os.getenv("PORTAL_DB","data/portal.sqlite")
    spool=os.getenv("FEED_DB","notes/ingress.sqlite")
    if verb=="unpack":
        checkpoint.load(rest[0],site,spool)
        return
    with store.connect(spool) as db:
        inbox=store.Inbox(db)
        if verb=="receive":inbox.receive(wire.batches(rest[0]))
        elif verb=="apply":print(json.dumps(Projector(inbox,site).apply((rest[0],int(rest[1])))))
        elif verb=="pack":checkpoint.save(rest[0],site,spool)
        elif verb=="status":print(json.dumps(inbox.status()))
        else:raise ValueError(verb)


if __name__=="__main__":main(sys.argv[1:])
