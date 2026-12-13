from .opening import replace


def apply(root,skip=()):
    if "F04" not in skip:
        p="services/rollup-analytics/src/projection.py"
        replace(root,p,'SELECT position,entry FROM inbox WHERE position>? ORDER BY position",(mark,)',
                'SELECT i.position,i.entry FROM inbox i LEFT JOIN handled h ON h.position=i.position WHERE h.position IS NULL ORDER BY i.position"')
        replace(root,p,'            if row["position"]!=mark+1:\n                break\n','')
        replace(root,p,'mark=row["position"]','mark=max(mark,row["position"])')
    if "F05" not in skip:
        replace(root,"services/order-core/src/bookings.py",
                'material=json.dumps(event,sort_keys=True,separators=(",",":"))',
                'material=json.dumps({k:v for k,v in event.items() if k!="carrier_ticket"},sort_keys=True,separators=(",",":"))')
    if "F06" not in skip:
        replace(root,"services/pricing-engine/src/valuation/basis.py",
                'CASH = Basis(Cut.RUN,', 'CASH = Basis(Cut.DEAL,')
    if "F07" not in skip:
        p="services/order-core/src/bookings.py"
        needle='        db.execute("INSERT INTO intake VALUES(?,?,?,?,?,?)"'
        replace(root,p,needle,'''        current=db.execute("SELECT phase FROM bookings WHERE segment_code=? AND booking_uuid=?",(sk,booking)).fetchone()
        if current and current["phase"]=="void" and op=="confirm":
            result["phase"]="void"
            voucher=None
'''+needle)
