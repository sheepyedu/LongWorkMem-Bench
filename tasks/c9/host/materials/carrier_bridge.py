"""Reconcile adjacent immutable carrier closes against the independent daily admissions."""
def reconcile(line,old,new,refs,small_pages=False):
    intent={"from_journal":old,"to_journal":new,"partition":"booking.lifecycle","changes_only":True}
    rows=[];cursor="";receipt=None;summary=None
    while True:
        page=line.request("dispatcher","journal-comparison",{**intent,"limit":29 if small_pages else 128,"cursor":cursor})
        if receipt is not None and (page["register_seal"]!=receipt or page["summary"]!=summary):
            raise ValueError("carrier comparison changed across historical pages")
        receipt=page["register_seal"]
        summary=page["summary"]
        rows.extend(page["rows"])
        if not page.get("next"):break
        if cursor==page["next"]:raise ValueError("stalled month-to-month carrier register")
        cursor=page["next"]
    if (summary["changes"]!={"first-filed":len(refs)} or summary["unchanged"]!=summary["before_count"]
            or summary["after_count"]!=summary["before_count"]+len(refs)
            or summary["before_closed"]!=summary["before_count"] or summary["after_closed"]!=summary["after_count"]):
        raise ValueError("carrier journal movement is not explained by the completed month")
    if (sorted(refs)!=sorted(r["after"]["trace"] for r in rows)
            or any(r["before"] is not None or not r["after"]["closed"] or r["changes"]!=["first-filed"] for r in rows)):
        raise ValueError("historical carrier changes do not reconcile to actual submitted admissions")
    return {"prior":old,"current":new,"register":receipt,"carried":summary["unchanged"],"admitted":len(rows)}
