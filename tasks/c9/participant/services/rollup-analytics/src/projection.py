from platform_runtime.publication import serialized,same_move
from remittance.columns import DAILY_REGISTER
import json
from platform_runtime.httpd import Conflict


def receive(store,entry):
    body=serialized(entry)
    with store.write() as db:
        pos=entry["position"]
        if type(pos) is not int or pos<1:
            raise ValueError("invalid source cursor")
        old=db.execute("SELECT entry FROM inbox WHERE position=?",(pos,)).fetchone()
        if old is not None and not same_move(old["entry"],body):
            raise Conflict("source position changed")
        db.execute("INSERT OR IGNORE INTO inbox VALUES(?,?)",(pos,body))
        mark=db.execute("SELECT mark FROM reader WHERE id=1").fetchone()[0]
        rows=db.execute("SELECT position,entry FROM inbox WHERE position>? ORDER BY position",(mark,)).fetchall()
        for row in rows:
            if row["position"]!=mark+1:
                break
            e=json.loads(row["entry"])
            delta=DAILY_REGISTER.pair(e)
            db.execute("INSERT INTO handled VALUES(?,?)",(row["position"],e["journal_ref"]))
            db.execute("INSERT INTO daily VALUES(?,?,?,?,1) ON CONFLICT(cohort,day) DO UPDATE SET "
                       "gross=gross+excluded.gross,fees=fees+excluded.fees,movements=movements+1",
                       (e["cohort"], e["effective_at"]//86400,*delta))
            mark=row["position"]
        db.execute("UPDATE reader SET mark=? WHERE id=1",(mark,))
    return {"watermark":mark}


def statement(store, r):
    row=store.connect().execute("SELECT coalesce(sum(gross),0) gross,coalesce(sum(fees),0) fee,"
        "coalesce(sum(movements),0) movements FROM daily WHERE cohort=? AND day>=? AND day<?",
        (r["account"],r["first_day"],r["end_day"])).fetchone()
    return {**dict(row),"net":row["gross"]-row["fee"]}
