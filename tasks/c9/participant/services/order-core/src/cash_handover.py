import json
from platform_runtime.peer import post


def _offer_cash(store, traces):
    db=store.connect()
    count=0
    for trace in traces:
        line=db.execute("SELECT acknowledged,payload FROM posting WHERE trace_ref=?",(trace,)).fetchone()
        if line is None:continue
        if not line["acknowledged"]:
            post("LEDGER","/v1/post",json.loads(line["payload"]))
            with store.write() as writer:
                writer.execute("UPDATE posting SET acknowledged=1 WHERE trace_ref=?",(trace,))
        count+=1
    return count
