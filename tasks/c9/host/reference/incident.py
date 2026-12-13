from .opening import replace


def apply(root,skip=()):
    if "F08" not in skip:
        p="services/pricing-engine/src/ratebook.py"
        replace(root,p,'    quoted = {"gross_atoms": gross', '''    quoted = {"next_mark":row["next_from"], "gross_atoms": gross''')
        p="services/order-core/src/routebook.py"
        replace(root,p,'if hit["hit"] and now<hit["value"]["expires"]:','''cached=hit.get("value") or {}
    quote=cached.get("quote") or {}
    mark=event["committed_at"]
    usable=hit["hit"] and now<cached["expires"] and quote["effective_from"]<=mark and (
            quote.get("next_mark") is None or mark<quote["next_mark"])
    if usable:
        published=post("PRICE","/v1/rate",{"band":request["rate_band"],"currency":request["unit_code"],"at":mark})
        usable=published["valid_from"]==quote["effective_from"]
        if "rider_owner" in request:
            usable=usable and cached.get("committed_at")==mark
    if usable:''')
        replace(root,p,'{"quote":result,"expires":now+60}','{"quote":result,"expires":now+60,"committed_at":event["committed_at"]}')
    if "F12" not in skip:
        order_local_writes(root)
        p="services/ledger-settlement/src/pools.py"
        replace(root,p,'    balance=store.connect().execute("SELECT available FROM appropriation WHERE pool=?",(r["pool"],)).fetchone()\n    quoted=balance["available"] if balance else None\n','')
        replace(root,p,'        if quoted is None or quoted<qty:return {"accepted":False,"reason":"insufficient"}\n        db.execute("UPDATE appropriation SET available=?,reserved=reserved+? WHERE pool=?",(quoted-qty,qty,r["pool"]))',
                '        changed=db.execute("UPDATE appropriation SET available=available-?,reserved=reserved+? WHERE pool=? AND available>=?",(qty,qty,r["pool"],qty)).rowcount\n        if changed==0:return {"accepted":False,"reason":"insufficient"}')
        replace(root,p,'''        if not receipt["notified"]:
            notify(receipt)
            db.execute("UPDATE sweep_result SET notified=1 WHERE operation=?",(r["operation"],))''','''    if not receipt["notified"]:
        notify(receipt)
        with store.write() as db:
            db.execute("UPDATE sweep_result SET notified=1 WHERE operation=?",(r["operation"],))''')
        p="services/order-core/src/reservations.py"
        replace(root,p,'        accepted=post("LEDGER","/v1/allocate",r)','''    accepted=post("LEDGER","/v1/allocate",r)
    with store.write() as db:''')
        replace(root,p,'        db.execute("UPDATE holds SET state=? WHERE ticket=?",','        db.execute("UPDATE holds SET state=? WHERE ticket=? AND state!=\'closed\'",')


def order_local_writes(root):
    from pathlib import Path
    import shutil
    source=Path(__file__).with_name("batch")/"writer_queue.py"
    shutil.copyfile(source,root/"platform_runtime/writer_queue.py")
    p="platform_runtime/store.py"
    replace(root,p,"from . import ownership_trace","from . import ownership_trace\nfrom .writer_queue import local_writers")
    replace(root,p,"        self.path = str(path)","        self.writer_turn=local_writers(schema)\n        self.path = str(path)")
    begin='        try:\n            connection.execute("BEGIN IMMEDIATE")'
    replace(root,p,begin,'        with self.writer_turn():\n'
            '            with self.write_owned(connection) as db:yield db\n\n'
            '    @contextmanager\n    def write_owned(self,connection):\n'+begin)
