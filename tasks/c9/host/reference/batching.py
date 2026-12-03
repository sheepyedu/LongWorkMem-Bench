"""Deploy batch-compatible paths alongside legacy endpoints; use old calls in a mixed fleet."""
from pathlib import Path
import shutil
from .opening import replace


def apply(root):
    p="platform_runtime/store.py"
    replace(root,p,'        ownership_trace.emit("writer-request")','''        if connection.in_transaction:
            yield connection
            return
        ownership_trace.emit("writer-request")''')
    src=Path(__file__).with_name("batch")
    shutil.copyfile(src/"rolling.py",root/"platform_runtime/rolling.py")
    shutil.copyfile(src/"pump.py",root/"services/order-core/src/batch_pump.py")
    shutil.copyfile(src/"closing.py",root/"services/ledger-settlement/src/closing.py")
    for svc,entry,func in [("pricing-engine","quotes","quote"),("ledger-settlement","post-file","append"),("rollup-analytics","receive-file","receive")]:
        p=f"services/{svc}/src/main.py"
        pre='from contextlib import nullcontext\n' if svc=="pricing-engine" else ""
        scope='nullcontext()' if svc=="pricing-engine" else 'store.write()'
        block=pre+f'''def file_operation(store, items):
    if not isinstance(items,list) or not 1<=len(items)<=1024:
        raise ValueError("invalid batch cardinality")
    with {scope}:
        return [{func}(store,item) for item in items]


'''
        replace(root,p,'if __name__=="__main__":',block+'if __name__=="__main__":')
        replace(root,p,'    run({','    run({"/v1/'+entry+'":file_operation,')
    p="services/order-core/src/main.py"
    replace(root,p,'from bookings import step,pump','from bookings import step,pump\nfrom batch_pump import drain_events')
    replace(root,p,'"/v1/pump":pump','"/v1/pump":lambda s,r: drain_events(s,r) if r.get("fleet_mode")=="bulk-v2" else pump(s,r)')
    p="services/ledger-settlement/src/main.py"
    replace(root,p,'from publish import drain','from publish import drain\nfrom closing import closing_file')
    replace(root,p,'"/v1/publish":drain','"/v1/publish":lambda s,r: closing_file(s,r) if r.get("fleet_mode")=="bulk-v2" else drain(s,r)')
    # Cover hot backlog, historical lookup, and reporting gap scans with narrow indexes.
    for name,stmt in [('booking','CREATE INDEX pending_posts ON posting(acknowledged,trace_ref) WHERE acknowledged=0;'),
                      ('ledger','CREATE INDEX journal_ordering ON journal(cohort,source_position,position);')]:
        path=root/f'infra/migrations/{name}.sql'
        path.write_text(path.read_text()+'\n'+stmt.replace('CREATE INDEX ','CREATE INDEX IF NOT EXISTS ')+'\n')
    p="services/rollup-analytics/src/projection.py"
    replace(root,p,'SELECT i.position,i.entry FROM inbox i LEFT JOIN handled h ON h.position=i.position WHERE h.position IS NULL ORDER BY i.position"',
              'SELECT i.position,i.entry FROM inbox i LEFT JOIN handled h ON h.position=i.position WHERE i.position=? AND h.position IS NULL",(pos,)')
