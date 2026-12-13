"""Deliver due instructions through the same ledger and booking callback as manual collection."""
import json
from correspondence.advice import label,packed
from platform_runtime.httpd import Conflict
from .civil import moment
from .runbook import find,identify,summary


def execute_warrant(store,request):
    from pools import sweep
    ticket=label(request["ticket"],"ticket");at=request["at"];moment(at)
    row=store.connect().execute("SELECT operation,due,completed FROM standing_warrant WHERE ticket=?",(ticket,)).fetchone()
    if row is None:raise ValueError("no signed schedule for warrant")
    if at<row["due"]:raise Conflict("warrant is not due under its signed schedule")
    result=sweep(store,{"ticket":ticket,"operation":row["operation"]})
    with store.write() as db:
        db.execute("UPDATE standing_warrant SET completed=1 WHERE ticket=?",(ticket,))
    return {"ticket":ticket,"operation":row["operation"],"released":result["released"]}


def deliver(store,request):
    row=identify(store.connect(),request)
    if row["state"]=="done":return json.loads(row["receipt"])
    at=request["at"];moment(at)
    if row["state"]!="leased" or row["deadline"]<=at:raise Conflict("lease expired before delivery")
    receipt=execute_warrant(store,{"at":at,"ticket":row["ticket"]})
    # The external desk may have accepted the release before a process restart.
    # Every generation uses the warrant's same original operation identity.
    with store.write() as db:
        current=identify(db,request)
        if current["state"]=="done":return json.loads(current["receipt"])
        if current["state"]!="leased":raise Conflict("run was retired during delivery")
        db.execute("UPDATE sweep_task SET state='done',receipt=? WHERE job=? AND ticket=?",
                   (packed(receipt),row["job"],row["ticket"]))
    return receipt


def close_run(store,request):
    name=label(request["job"],"run")
    with store.write() as db:
        find(db,name)
        outstanding=db.execute("SELECT count(*) FROM sweep_task WHERE job=? AND state IN ('pending','leased')",
                               (name,)).fetchone()[0]
        if outstanding:raise Conflict("unsettled warrant leases remain")
        db.execute("UPDATE sweep_run SET closed=1 WHERE job=?",(name,))
        result=summary(db,name)
        rows=db.execute("SELECT receipt FROM sweep_task WHERE job=? AND state='done' ORDER BY ordinal",(name,))
        receipts=[json.loads(row[0]) for row in rows]
        result["released"]=sum(r["released"] for r in receipts)
        result["operations"]=[r["operation"] for r in receipts]
        return result
